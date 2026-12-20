# -*- coding: utf-8 -*-
"""人名清洗规则（单一出处，供 parse_product_page 与 person_entities 共用）。

背景：Amazon byline 里存在占位名（Various / n/a / None）、公司名
（Cerebellum Corporation / Standard Deviants）与解析碎片（只有名或姓的单词），
若直接入库会污染 person / movie_person，进而污染演员-导演合作、导演榜等统计。
"""
from __future__ import annotations

import re

PLACEHOLDERS = {
    "various", "n/a", "na", "none", "null", "multi", "unknown", "unknowns",
    "jr.", "jr", "sr.", "sr", "dr", "mr", "mrs", "ms", "cast", "crew",
    "staff", "author", "editor", "producer", "director", "actor", "actress",
}

COMPANY_RE = re.compile(
    r"\b(corporation|corp\.?|inc\.?|ltd\.?|llc|studios?|productions?|"
    r"entertainment|pictures?|films?|media|company|records|presents|"
    r"distributors?|releasing|home video|interactive|cinema|video|"
    r"deviants|collective|ensemble|orchestra|band|quartet|players)\b", re.I)

# 明确的品牌/机构名（仅靠后缀判断不够）
BRAND_STOP = {
    "sinister cinema", "standard deviants", "cerebellum corporation",
    "just the facts", "the standard deviants", "various artists",
}

# 允许的“单名”（真正常用的艺名/单名），避免误杀
MONONYM_ALLOW = {"cher", "madonna", "beyonce", "prince", "sting", "bono", "eminem"}

TOKEN_RE = re.compile(r"^[A-Za-z][A-Za-z.'\-]*$")

# 占位短语：Artist Not Provided / Not Applicable / Various Artists / by Various / Various <群体>
# （2026-12-18 补充：此前漏掉的 31 个占位人物会污染演员/导演统计）
PLACEHOLDER_RE = re.compile(
    r"^(?:"
    r"not provided|not applicable|not specified|no artist listed|"
    r"(?:artist|artists|actors|actor|director|directors)\s+not\s+provided|"
    r"by\s+various|various(?:\s|/|$)"
    r")", re.I)


def norm_name(raw: str) -> str:
    return " ".join((raw or "").replace("\u00a0", " ").split())


def is_valid_person(raw: str) -> bool:
    """判断标签是否可作为人名入库。"""
    s = norm_name(raw)
    if not s:
        return False
    low = s.lower().strip(" .,")
    if low in PLACEHOLDERS:
        return False
    if PLACEHOLDER_RE.match(s):
        return False
    if low.startswith("http") or "@" in s:
        return False
    if COMPANY_RE.search(s):
        return False
    if low in BRAND_STOP:
        return False
    toks = [t for t in re.split(r"[\s]+", s) if t]
    if len(toks) == 1:
        # 单名：仅允许白名单，其余视为碎片（John / David / Trigger）
        return low.strip(".") in MONONYM_ALLOW
    if len(toks) > 6:
        return False
    # 至少一半 token 是正常的姓名片段
    good = sum(1 for t in toks if TOKEN_RE.match(t))
    return good >= max(2, len(toks) - 1)
