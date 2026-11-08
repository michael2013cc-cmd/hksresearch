from __future__ import annotations

import re
from datetime import date, timedelta

from .base import AnalyzerEvent, AnalyzerFact, AnalyzerResult, Evidence, quote_around

GOV_TAGS = {
    "更換董事或重要行政職能或職責的變更",
    "更換審核委員會成員",
    "更換薪酬委員會成員",
    "更換提名委員會成員",
    "更換公司秘書",
    "更換核數師",
    "董事名單和他們的地位和作用",
}

_TITLE_KEYWORDS = ("辭任", "辭職", "解任", "罷免", "核數師", "不再擔任")

# 动作词按此顺序判定：先具体后泛化，避免「重選退任董事」误判为退任。
_ACTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("辭任", ("辭任", "辭職", "辭去")),
    ("解任", ("解任", "罷免", "解聘", "終止委任")),
    ("重選", ("重選",)),
    ("續聘", ("續聘", "重新委任", "連任")),
    ("委任", ("獲委任", "獲選", "委任", "聘任", "任命")),
    ("調任", ("調任", "轉任")),
    ("退任", ("不再擔任", "卸任", "退任")),
)

# 角色词按关键性排序：一句含多个职务时取最关键者为主角色。
_ROLES: tuple[tuple[str, str], ...] = (
    ("核數師", "auditor"),
    ("董事長", "chairman"),
    ("首席財務官", "cfo"),
    ("首席財務總監", "cfo"),
    ("財務總監", "cfo"),
    ("總會計師", "cfo"),
    ("財務負責人", "cfo"),
    ("行政總裁", "ceo"),
    ("首席執行官", "ceo"),
    ("副總經理", "ceo"),
    ("總經理", "ceo"),
    ("總裁", "ceo"),
    ("聯席公司秘書", "company_secretary"),
    ("董事會秘書", "company_secretary"),
    ("公司秘書", "company_secretary"),
    ("獨立非執行董事", "director"),
    ("執行董事", "director"),
    ("非執行董事", "director"),
    ("職工董事", "director"),
    ("董事", "director"),
    ("委員會", "committee"),
    ("授權代表", "other"),
)

# 离任后没有继任即告警的角色（核数师离任单独 P0，见 decision-rules.md）。
_EXEC_ROLES = {"chairman", "ceo", "cfo", "company_secretary"}

_REASONS: tuple[tuple[str, str], ...] = (
    ("達到法定退休年齡", "退休"),
    ("退休年齡", "退休"),
    ("工作調整", "工作調整"),
    ("其他工作安排", "工作調整"),
    ("職業發展規劃", "職業發展規劃"),
    ("個人職業發展", "職業發展規劃"),
    ("健康", "健康原因"),
    ("滿六年", "任滿六年"),
    ("任期屆滿", "任期屆滿"),
    ("個人原因", "個人原因"),
)

_P_NAME_SUFFIX = re.compile(r"(先生|女士|博士|教授|醫生)")
# 英文姓名允许重音字符（Schröder），并支持头衔式英文姓（拿督Tan）。
_P_ENGLISH_NAME = re.compile(r"([A-Za-zÀ-ɏ][A-Za-zÀ-ɏ .'-]{0,40})$")
_P_HONORIFIC_EN = re.compile(r"(?:拿督|丹斯里|太平紳士|爵士|勳銜)\s*([A-Za-zÀ-ɏ][A-Za-zÀ-ɏ .'-]{1,30})")
_P_HISTORY_WORDS = re.compile(r"履歷|曾於|曾任|其後調任|其後轉任")
_P_CN_DATE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_P_CN_DATE_TEXT = re.compile(
    r"([二零〇一二三四五六七八九]{4})\s*年\s*([零〇一二三四五六七八九十]{1,3})\s*月\s*([零〇一二三四五六七八九十]{1,3})\s*日"
)
_P_EFFECTIVE = re.compile(
    r"(?:自|於|于)\s*"
    r"(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日"
    r"|[二零〇一二三四五六七八九]{4}\s*年\s*[零〇一二三四五六七八九十]{1,3}\s*月\s*[零〇一二三四五六七八九十]{1,3}\s*日)"
    r"\s*起?\s*(?:正式)?生效"
)
_P_ORG = re.compile(r"([\u4e00-\u9fffA-Za-z]{2,14}(?:會計師事務所有限公司|會計師事務所|律師事務所|有限公司))")
# 主语型机构名锚定动作词之前，并剥离「批准及追認」类动词头，防止吞入公告主语。
_P_ORG_TAIL = re.compile(
    r"(?:批准及追認|批准|追認|決議|議決|委任|續聘|重聘)?"
    r"([\u4e00-\u9fffA-Za-z]{2,12})(會計師事務所有限公司|會計師事務所|律師事務所|有限公司)\s*$"
)
_P_ACTING = re.compile(r"由[^。；]{0,20}?([\u4e00-\u9fff]{2,4})(?:先生|女士)\s*代行")
_P_NO_DISAGREEMENT = re.compile(r"並無(?:任何)?意見?分歧|並無分歧|沒有任何意見不一致|無任何意見分歧")
_P_DISAGREEMENT = re.compile(r"存在.{0,6}分歧|持有不同意見")

_CN_DIGIT = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

# 常见中文姓氏（含港式用字）；复姓单独判断，防止把「收到于建忠」误抽成姓名。
_CN_SURNAMES = set(
    "李王張劉陳楊黃趙周吳徐孫馬朱胡郭何林高羅鄭梁謝宋唐許韓馮鄧曹彭曾蕭田董袁潘蔣蔡余杜葉程蘇魏呂丁任沈姚盧姜崔鍾譚陸汪范金石廖賈夏韋方白鄒孟熊秦邱江尹薛段雷侯龍史陶黎賀顧毛郝龔邵萬錢嚴覃溫戴洪孔簡湯龐樊蘭殷施麥游繆區歐霍關馬凌聶齊饒盛童衛文翁伍易尤俞詹祝莊卓于肖傅賴岑阮康佘葛倪顏晏季裘闞衡楚艾鬱燕儲"
)
_COMPLEX_SURNAMES = ("歐陽", "司馬", "上官", "諸葛", "司徒", "夏侯", "皇甫", "慕容", "長孫", "尉遲", "公孫", "令狐")

# 确认/致意段落中的动作词只是回顾，不是新变更。
_CONFIRM_MARKERS = ("確認", "敦請", "垂注", "分神垂注")

# 「（標題殘留）於該辭任後，…」的衔接前缀会让动作误判为辭任，先剥离。
_P_TRANSITION = re.compile(r"^[^。；]{0,35}?(?:辭任|退任|卸任|離任|解任)後[，,]?\s*")

# 「季蕾女士（「季女士」）」的括号别名：简称句靠它还原全名，避免向前文盲配。
_P_ALIAS = re.compile(
    r"([\u4e00-\u9fff]{2,4}|[A-Za-zÀ-ɏ][A-Za-zÀ-ɏ .'-]{1,40}?)(?:先生|女士|博士|教授)\s*（「([^」]{1,24})」）"
)
_P_SHORT_NAME = re.compile(
    r"((?:[\u4e00-\u9fff]{1,2}|[A-Za-zÀ-ɏ][A-Za-zÀ-ɏ .'-]{0,30})(?:先生|女士|博士|教授))"
)


def build_alias_map(text: str) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for match in _P_ALIAS.finditer(text):
        full = match.group(1).strip()
        short = match.group(2).strip()
        if full and short and full != short:
            aliases.setdefault(short, full)
    return aliases


def _strip_transition(sentence: str) -> str:
    return _P_TRANSITION.sub("", sentence)


def _strip_parentheses(text: str) -> str:
    """剔除全角括号插入语（履历补充、别名注释），再算姓名与动词的距离。"""
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"（[^（）]*）", "", text)
    return text


def _predicate_hit(sentence: str) -> tuple[str, int, str] | None:
    """姓名+称谓之后 18 字内的首个动作词视为谓语：返回 (动作, 动词位置, 姓名)。

    「陳嘉聰先生將會獲委任為公司秘書…以填補陳先生辭任後之空缺」的謂語是委任，
    句尾提及的辭任只是背景，不能凭词表顺序劫持动作。
    """
    suffix = _P_NAME_SUFFIX.search(sentence)
    if not suffix:
        return None
    anchor = suffix.end()
    window = sentence[anchor:anchor + 18]
    for action, words in _ACTIONS:
        positions = [position for position in (window.find(word) for word in words)
                     if position >= 0]
        if positions:
            name = _extract_name(sentence)
            return action, anchor + min(positions), name
    return None


def _cn_name_before(text: str, end: int) -> str | None:
    """在 text[:end] 末尾取中文姓名：先复姓+2 字，再单姓 3 字，再单姓 2 字。

    「委任楊毅」的动词尾「任」会被误当姓氏：3 字候选剪掉动词尾再试；
    2 字候选若仍是动词尾（如「委任楊先生」的「任楊」），视为简称返回 None 交给上层回退。
    """
    chars = []
    index = end - 1
    while index >= 0 and "\u4e00" <= text[index] <= "\u9fff" and len(chars) < 4:
        chars.append(text[index])
        index -= 1
    cn = "".join(reversed(chars))
    if len(cn) >= 4 and cn[:2] in _COMPLEX_SURNAMES:
        return cn[:4]
    window_prev = text[index] if index >= 0 else ""
    for length in (3, 2):
        if len(cn) < length:
            continue
        pos = len(cn) - length
        head = cn[pos]
        prev = cn[pos - 1] if pos >= 1 else window_prev
        if head in "任命聘選" and prev in "委命聘選授":
            if length == 2:
                return None  # 简称场景（委任楊先生），上层回退找全名
            continue
        if head in _CN_SURNAMES:
            return cn[-length:]
    return None


def _extract_name(text: str) -> str | None:
    """抽取「姓名 + 先生/女士」中的人名；姓名以姓氏校验防止吞入前缀。"""
    match = _P_NAME_SUFFIX.search(text)
    if not match:
        honorific = _P_HONORIFIC_EN.search(text)
        return honorific.group(1).strip() if honorific else None
    tail = text[:match.start()].rstrip()
    cn = _cn_name_before(tail, len(tail))
    if cn:
        return cn
    english = _P_ENGLISH_NAME.search(tail)
    return english.group(1).strip() if english else None


def _cn_value(text: str) -> int:
    """年份按逐位读法（二零二六→2026），月日按数值读法（三十一→31）。"""
    if len(text) >= 4:
        return int("".join(str(_CN_DIGIT[ch]) for ch in text if ch in _CN_DIGIT))
    if "十" in text:
        head, _, tail = text.partition("十")
        head_v = _CN_DIGIT[head] if head else 1
        tail_v = _CN_DIGIT[tail] if tail else 0
        return head_v * 10 + tail_v
    return _CN_DIGIT.get(text, 0)


def _arabic_or_cn(raw: str) -> str | None:
    arabic = _P_CN_DATE.search(raw)
    if arabic:
        return f"{int(arabic.group(1)):04d}-{int(arabic.group(2)):02d}-{int(arabic.group(3)):02d}"
    cn = _P_CN_DATE_TEXT.search(raw)
    if not cn:
        return None
    year, month, day = cn.groups()
    try:
        return f"{_cn_value(year):04d}-{_cn_value(month):02d}-{_cn_value(day):02d}"
    except ValueError:
        return None


def parse_effective_date(text: str) -> str | None:
    """「自 X 起生效」句式中的日期。"""
    match = _P_EFFECTIVE.search(text)
    return _arabic_or_cn(match.group(1)) if match else None


def _sole_effective_date(text: str) -> str | None:
    """全文生效日仅有一个时才回退使用；多事件公告不做跨句猜测。"""
    dates = {_arabic_or_cn(match.group(1))
             for match in _P_EFFECTIVE.finditer(text)}
    return next(iter(dates)) if len(dates) == 1 else None


# 宾语组里出现这些结构词说明匹配跨过了句子的其他成分，弃用并尝试下一处。
_DIRTY_GROUP = re.compile(r"董事會|核數師|本公司|本行|決議|集團|委員會|建議")
_P_APPOINT_AS = re.compile(r"(解聘|罷免|辭退|委任|聘任|任命)\s*(.{2,24}?)\s*(?:作為|為)")


def _appoint_hit(sentence: str) -> tuple[str, str, int] | None:
    """「解聘X為核數師／委任X為董事」谓语结构：返回 (姓名, 动作, 动词位置)。

    长句中首个匹配可能跨过其他成分（組含「董事會」等），遍历取首个合规组；
    单字中文（「委任楊先生」的简称）返回 None，由上层按别名回退找全名。
    """
    for match in _P_APPOINT_AS.finditer(sentence):
        name = match.group(2).strip()
        name = re.sub(r"\s*(?:先生|女士|博士|教授)$", "", name).strip()
        name = re.sub(r"作$", "", name).strip()  # 「羅兵咸永道作為」的「作為」连词
        if not name or len(name) > 16 or re.search(r"[\s，。；、（）()「」]", name):
            continue
        if _DIRTY_GROUP.search(name):
            continue
        if len(name) == 1 and re.match(r"[\u4e00-\u9fff]", name):
            return None
        verb = match.group(1)
        action = "解任" if verb in ("解聘", "罷免", "辭退") else "委任"
        return name, action, match.start()
    return None


def _role_of(sentence: str, from_pos: int = 0) -> tuple[str, str] | None:
    """返回 (原始角色词, role_class)：从动作词之后按位置取最靠前者，同位置取更长词。

    「董事會」不是角色（董事會秘書除外），先占位避免劫持角色判定；
    位置优先可避免「非執行董事」被内部的「執行董事」抢先。
    """
    tmp = re.sub(r"董事會(?!秘書)", "◇◇", sentence)
    hits: list[tuple[int, int, str, str]] = []
    for needle, role_class in _ROLES:
        start = max(from_pos, 0)
        while True:
            position = tmp.find(needle, start)
            if position < 0:
                break
            hits.append((position, -len(needle), needle, role_class))
            start = position + 1
    if not hits:
        return None
    hits.sort()
    return hits[0][2], hits[0][3]


def _action_of(sentence: str) -> str | None:
    for action, words in _ACTIONS:
        if any(word in sentence for word in words):
            return action
    return None


def _action_hit(sentence: str) -> tuple[str, int] | None:
    """返回 (动作, 该动作词位置)。

    按 _ACTIONS 词表顺序判定（「因工作調任已辭任」是辭任不是調任），
    位置用于角色搜索起点，避免标题残留干扰。
    """
    for action, words in _ACTIONS:
        positions = [position for position in (sentence.find(word) for word in words)
                     if position >= 0]
        if positions:
            return action, min(positions)
    return None


def _reason_of(sentence: str) -> str | None:
    for needle, label in _REASONS:
        if needle in sentence:
            return label
    match = re.search(r"因(?:彼本身的|其)?([^。；，]{2,14}?)(?:，|。|已|而辭)", sentence)
    return match.group(1).strip() if match else None


def _acting_of(text: str) -> str | None:
    match = _P_ACTING.search(text)
    if not match:
        return None
    # 捕获组可能含姓名前缀（行長吳洪濤），按姓氏校验收窄。
    return _cn_name_before(match.group(1), len(match.group(1)))


def disagreement_status(text: str) -> str | None:
    if _P_NO_DISAGREEMENT.search(text):
        return "無"
    if _P_DISAGREEMENT.search(text):
        return "有"
    return None


def _all_dates(sentence: str) -> list[date]:
    dates: list[date] = []
    for match in _P_CN_DATE.finditer(sentence):
        try:
            dates.append(date(int(match.group(1)), int(match.group(2)), int(match.group(3))))
        except ValueError:
            continue
    for match in _P_CN_DATE_TEXT.finditer(sentence):
        raw = f"{match.group(1)}年{match.group(2)}月{match.group(3)}日"
        parsed = _arabic_or_cn(raw)
        if parsed:
            try:
                dates.append(date.fromisoformat(parsed))
            except ValueError:
                continue
    return dates


def _is_history(sentence: str, as_of: date) -> bool:
    """履历段/历史职务句：含履历措辞，或句中日期全部早于公告日 180 天以上。"""
    if _P_HISTORY_WORDS.search(sentence):
        return True
    dates = _all_dates(sentence)
    return bool(dates) and max(dates) < as_of - timedelta(days=180)


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"[。；！？]", text)
    return [part.strip() for part in parts if part.strip()]


class GovernanceAnalyzer:
    family = "governance"

    def matches(self, ann) -> bool:
        if ann.doc_group != "公告及通告":
            return False
        if set(ann.headline_tags or []) & GOV_TAGS:
            return True
        title = ann.title or ""
        return any(word in title for word in _TITLE_KEYWORDS)

    def analyze(self, ann, text: str, ctx=None,
                pages: list[tuple[int, str]] | None = None) -> AnalyzerResult:
        title = ann.title or ""
        if "董事名單" in title and "辭任" not in title:
            return AnalyzerResult(analyzer=self.family,
                                  events=[self._list_event(ann, title, pages)])

        changes = self._extract_changes(text, ann.published_at.date())
        if not changes:
            return AnalyzerResult(
                analyzer=self.family, warnings=["未抽取到人事變動，需人工復核原文"]
            )
        self._mark_successors(changes)
        acting = _acting_of(text)
        disagreement = disagreement_status(text)
        events = [
            self._build_event(ann, change, text, acting, disagreement, pages)
            for change in changes
        ]
        return AnalyzerResult(analyzer=self.family, events=events)

    # ---- 抽取 ----

    def _extract_changes(self, text: str, as_of: date) -> list[dict]:
        changes: list[dict] = []
        seen: set[tuple[str, str, str]] = set()
        aliases = build_alias_map(text)
        for raw_sentence in _split_sentences(text):
            if any(marker in raw_sentence for marker in _CONFIRM_MARKERS):
                continue  # 确认/致意段中的动作词只是回顾，不是新变更
            if _is_history(raw_sentence, as_of):
                continue  # 履历段中的獲委任是历史职务，不是本次变更
            sentence = _strip_parentheses(_strip_transition(raw_sentence))
            appoint = _appoint_hit(sentence)
            predicate = _predicate_hit(sentence)
            hit = _action_hit(sentence)
            # 谓语优先级：為字结构 > 姓名锚定 > 词表顺序。
            if appoint:
                action, role_from = appoint[1], appoint[2]
            elif predicate and predicate[2]:
                action, role_from = predicate[0], predicate[1]
            elif hit:
                action, role_from = hit
            else:
                continue
            role = _role_of(sentence, role_from)
            if role is None:
                continue
            name = self._person_name(sentence, action, role_from, appoint,
                                     predicate, aliases)
            if name is None:
                continue
            key = (action, role[1], name)
            if key in seen:
                continue
            seen.add(key)
            changes.append({
                "action": action,
                "role_text": role[0],
                "role_class": role[1],
                "person": name,
                "sentence": raw_sentence,
            })
        return changes

    def _person_name(self, sentence: str, action: str, action_pos: int,
                     appoint, predicate, aliases: dict[str, str]) -> str | None:
        # 姓名+称谓模式最可靠；姓名须靠近动作词（长句中远处的他人姓名不算）。
        name = _extract_name(sentence)
        if name and abs(sentence.find(name) - action_pos) <= 40:
            return name
        if predicate and predicate[2]:
            return predicate[2]
        if appoint:
            return appoint[0]
        if "核數師" in sentence and action in ("辭任", "解任"):
            # 主语型（「批准及追認X 會計師事務所辭任」）：机构名紧邻动作词，且剥离动词头。
            action_word = next((word for word in ("辭任", "解任", "解聘", "罷免", "辭退")
                                if sentence.find(word) >= 0), "")
            if action_word:
                before = sentence[:sentence.find(action_word)][-40:]
                match = _P_ORG_TAIL.search(before)
                if match:
                    return match.group(1) + match.group(2)
        # 简称句（陳女士／楊先生）：按公告内的括号别名还原全名，查不到则放弃。
        short = _P_SHORT_NAME.search(sentence)
        if short:
            return aliases.get(short.group(1))
        return None

    def _mark_successors(self, changes: list[dict]) -> None:
        """离任事件若同公告存在同类角色的委任，则视为已有继任。"""
        appointed: set[str] = {
            change["role_class"] for change in changes
            if change["action"] in ("委任", "續聘")
        }
        for change in changes:
            change["has_successor"] = (
                change["role_class"] in appointed
                if change["action"] in ("辭任", "解任", "退任") else None
            )

    # ---- 事件构建 ----

    def _materiality(self, change: dict) -> float:
        role = change["role_class"]
        action = change["action"]
        if role == "auditor" and action in ("辭任", "解任"):
            return 100.0
        if role in _EXEC_ROLES and action in ("辭任", "解任", "退任"):
            return 80.0 if not change.get("has_successor") else 50.0
        if action in ("辭任", "解任", "退任"):
            return 30.0
        if action in ("委任", "續聘"):
            return 30.0 if role in _EXEC_ROLES else 20.0
        return 15.0

    def _build_event(self, ann, change: dict, text: str, acting: str | None,
                     disagreement: str | None,
                     pages: list[tuple[int, str]] | None) -> AnalyzerEvent:
        sentence = change["sentence"]
        # 生效日优先取本句；本句没有时，全文仅出现一个生效日才回退（避免时序表误配）。
        effective_value = parse_effective_date(sentence) or _sole_effective_date(text)
        reason = _reason_of(sentence)
        facts: list[AnalyzerFact] = [
            self._fact("person", change["person"], sentence, pages),
            self._fact("role", change["role_text"], sentence, pages),
            self._fact("role_class", change["role_class"], sentence, pages),
        ]
        if effective_value:
            facts.append(self._fact("effective_date", effective_value, sentence, pages))
        if reason:
            facts.append(self._fact("reason", reason, sentence, pages))
        if change.get("has_successor"):
            facts.append(self._fact("has_successor", "是", sentence, pages))
        if acting and change["role_class"] in _EXEC_ROLES \
                and change["action"] in ("辭任", "解任", "退任"):
            facts.append(self._fact("acting", acting, sentence, pages))
        if disagreement and change["action"] in ("辭任", "解任", "退任"):
            facts.append(self._fact("disagreement", disagreement, sentence, pages))

        summary = f"{change['person']} {change['action']} {change['role_text']}"
        if effective_value:
            summary += f"，自 {effective_value} 生效"
        return AnalyzerEvent(
            family=self.family,
            type=change["action"],
            code=ann.primary_code,
            news_id=ann.news_id,
            effective_date=date.fromisoformat(effective_value) if effective_value else None,
            direction="unclear" if change["action"] in ("辭任", "解任") else "neutral",
            materiality=self._materiality(change),
            confidence=1.0,
            summary=summary,
            facts=facts,
        )

    def _list_event(self, ann, title: str,
                    pages: list[tuple[int, str]] | None) -> AnalyzerEvent:
        return AnalyzerEvent(
            family=self.family,
            type="名單",
            code=ann.primary_code,
            news_id=ann.news_id,
            direction="neutral",
            materiality=10.0,
            summary=f"{ann.stock_name} 刊發董事名單（例行）",
            facts=[self._fact("document", "董事名單", title, pages)],
        )

    def _fact(self, key: str, value: str, source: str,
              pages: list[tuple[int, str]] | None) -> AnalyzerFact:
        needle = source[:12] or value
        quote = quote_around(source, needle)
        page = None
        if pages and quote:
            page = next((number for number, content in pages if quote in content), None)
        return AnalyzerFact(
            key=key,
            value=value,
            evidence=Evidence(page=page, quote=quote),
            confidence=1.0,
        )
