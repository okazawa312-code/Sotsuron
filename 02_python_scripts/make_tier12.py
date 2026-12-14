#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
output/make_tier12.py
有名人候補1,615名の自動判定結果 (celeb_auto_results.csv) から、
Tier 1/2（752件）のうち「要確認59件」を抽出・分類・振り分けし、以下の5ファイルを出力するスクリプト：
  1. output/tier12_review_59.csv
  2. output/tier12_current_752.csv
  3. output/tier12_final.csv
  4. output/tier12_excluded.csv
  5. output/tier12_summary.md

※外部APIや乱数に一切依存せず、同一入力に対して常に同一出力を再現します。
※既存の celeb_auto_results.csv 等は一切上書きしません。
"""

import os
import sys
import io
import re
import argparse
import urllib.parse
import unicodedata
from typing import Dict, Any, Tuple, List, Optional
import pandas as pd


def setup_stdio():
    if sys.stdout.encoding != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    if sys.stderr.encoding != "utf-8":
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def extract_wiki_title(url: Any) -> str:
    if not isinstance(url, str) or "/wiki/" not in url:
        return ""
    raw_part = url.split("/wiki/")[-1]
    return urllib.parse.unquote(raw_part).replace("_", " ").strip()


def strip_disambig_parens(wiki_title: str) -> str:
    if not wiki_title:
        return ""
    return re.sub(r"\s*[\(（].*?[\)）]$", "", wiki_title).strip()


def normalize_for_page_match(text: str) -> str:
    """
    ページ名一致判定用の正規化（NFKC、空白・中黒『・』除去、異体字『髙→高』統一）
    """
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.replace("・", "").replace(" ", "").replace("　", "").replace("髙", "高")
    return s.strip()


# -----------------------------------------------------------------------------
# A (celeb_auto_results.csv) の wikipedia_url と notes から risk_flags を算出するルール
# -----------------------------------------------------------------------------
NONPERSON_NOTES_RE = re.compile(
    r"(?:中華料理|四川料理|丼料理|寿司を供する飲食店|そば粉で作られた|福岡県の郷土料理|鶏肉で作る|"
    r"不動産の売買|乾皮症|インナードライ|歯科医学|ウィキメディアのカテゴリ|大学の学部|"
    r"high school and middle school|連続した順序|日計り取引|自動車生産企業を会員)"
)

GROUP_NOTES_OR_TITLE_RE = re.compile(
    r"(?:お笑いコンビ|ロックバンド|音楽ユニット|女性アイドルグループ|ガールズグループ|"
    r"スリーピース・ロックバンド|日本のバンド|Japanese Orchestra|女性ダンスチーム)"
)


def compute_risk_info(row: pd.Series) -> Tuple[str, str, str]:
    """
    各行について (wiki_title, page_match, risk_flags) を算出する。
    """
    p_name = str(row.get("person_name", "")).strip()
    w_url = str(row.get("wikipedia_url", "") or "")
    notes = str(row.get("notes", "") or "")

    w_title = extract_wiki_title(w_url)
    w_base = strip_disambig_parens(w_title)

    if not w_title:
        page_match = "no_page"
    elif w_title == p_name:
        page_match = "exact"
    elif w_base == p_name:
        page_match = "base_match_with_disambig"
    elif normalize_for_page_match(w_base) == normalize_for_page_match(p_name):
        page_match = "normalized_match"
    else:
        page_match = "mismatch"

    flags: List[str] = []
    if page_match in ("mismatch", "base_match_with_disambig"):
        flags.append("wiki_page_mismatch")

    if NONPERSON_NOTES_RE.search(notes):
        flags.append("nonperson_suspected")

    if GROUP_NOTES_OR_TITLE_RE.search(notes) or GROUP_NOTES_OR_TITLE_RE.search(w_title):
        # 個人名候補がグループ記事に飛んでいる場合、またはグループページ該当
        if page_match in ("mismatch", "base_match_with_disambig"):
            flags.append("group_page")

    return w_title, page_match, ",".join(flags)


# -----------------------------------------------------------------------------
# 要確認59件の個別精査・分類辞書
# review_category 固定値: 非人物 / 別人物 / グループメンバー / 別名・表記ゆれ / 本人確認済み / 判断不能
# recommended_action 固定値: Tier維持 / Tier3へ変更 / Tier0へ変更（除外） / 保留（追加確認）
# -----------------------------------------------------------------------------
REVIEW_DECISIONS: Dict[str, Dict[str, Any]] = {
    # === 1. 非人物（21件）：料理・食品・企業・一般名詞・組織・資格 -> Tier0へ変更（除外） ===
    "不動産屋": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『不動産会社』は業種・一般名詞であり人物ではないためTier0（除外）",
        "reviewer_note": "業種・一般名詞の誤抽出",
    },
    "乾燥肌": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『乾皮症』は皮膚症状・一般名詞であり人物ではないためTier0（除外）",
        "reviewer_note": "美容・皮膚用語の誤抽出",
    },
    "寿司屋": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『寿司屋』は飲食店業態・一般名詞であり人物ではないためTier0（除外）",
        "reviewer_note": "飲食店一般名詞",
    },
    "情報学環": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "企業",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『東京大学大学院情報学環・学際情報学府』は大学教育組織であり人物ではないためTier0（除外）",
        "reviewer_note": "大学組織名",
    },
    "歯医者": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『歯科医師』は職業・国家資格の一般名詞であり特定個人ではないためTier0（除外）",
        "reviewer_note": "職業・資格名",
    },
    "焼肉屋": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia『Category:焼肉店』は飲食店カテゴリ・一般名詞であり人物ではないためTier0（除外）",
        "reviewer_note": "飲食店一般名詞",
    },
    "人間環境学部": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "企業",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『環境科学部』は大学の学部・組織名であり人物ではないためTier0（除外）",
        "reviewer_note": "大学学部・組織名",
    },
    "品川女子学院": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "企業",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『品川女子学院中等部・高等部』は学校・教育機関であり人物ではないためTier0（除外）",
        "reviewer_note": "学校・組織名",
    },
    "回鍋肉": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "製品",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『回鍋肉』は中華料理・食品名であり人物ではないためTier0（除外）",
        "reviewer_note": "料理・食品名",
    },
    "大阪市音楽団": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "企業",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『Osaka Shion Wind Orchestra』は一般社団法人・吹奏楽団体（組織）であり個人ではないためTier0（除外）",
        "reviewer_note": "音楽団体・法人組織",
    },
    "天津飯": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "製品",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『天津飯』は料理・食品名であり人物ではないためTier0（除外）",
        "reviewer_note": "料理・食品名",
    },
    "後継者": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『後継』は一般名詞であり特定人物ではないためTier0（除外）",
        "reviewer_note": "一般名詞",
    },
    "棒々鶏": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "製品",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『棒棒鶏』は料理・食品名であり人物ではないためTier0（除外）",
        "reviewer_note": "料理・食品名",
    },
    "海鮮丼": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "製品",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『海鮮丼』は料理・食品名であり人物ではないためTier0（除外）",
        "reviewer_note": "料理・食品名",
    },
    "混合肌": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『インナードライ』は肌質・美容一般名詞であり人物ではないためTier0（除外）",
        "reviewer_note": "美容・一般名詞",
    },
    "短期売買": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『デイトレード』は金融取引手法・一般名詞であり人物ではないためTier0（除外）",
        "reviewer_note": "金融用語・一般名詞",
    },
    "筑前煮": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "製品",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『がめ煮』（筑前煮）は郷土料理・食品名であり人物ではないためTier0（除外）",
        "reviewer_note": "料理・食品名",
    },
    "自工会": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "企業",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『日本自動車工業会』は業界団体・組織であり人物ではないためTier0（除外）",
        "reviewer_note": "業界団体・組織名",
    },
    "蕎麦屋": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "一般名詞",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『蕎麦』は食品・一般名詞であり人物ではないためTier0（除外）",
        "reviewer_note": "食品・飲食店一般名詞",
    },
    "麻婆豆腐": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "製品",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『麻婆豆腐』は中華料理・食品名であり人物ではないためTier0（除外）",
        "reviewer_note": "料理・食品名",
    },
    "麻辣湯": {
        "review_category": "非人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "製品",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『麻辣湯』は四川料理・食品名であり人物ではないためTier0（除外）",
        "reviewer_note": "料理・食品名",
    },

    # === 2. 別人物（7件）：同姓同名の別人記事への誤マッチ等 -> Tier0へ変更（除外） ===
    "河口まなぶ": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "候補名『河口まなぶ』とWikipedia記事名『河口学』の表記不一致につき、判定例基準に従い別人物扱いとしてTier0（除外）",
        "reviewer_note": "指定判定例（河口まなぶ→河口学：別人物・Tier0）に準拠",
    },
    "小林亮平": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "松井証券動画の出演者は金融解説者の小林亮平氏であり、Wikipedia記事『The SALOVERS』（ロックバンドのギタリスト）は同姓同名の別人物のためTier0（除外）",
        "reviewer_note": "同姓同名のバンドメンバー記事への誤マッチ",
    },
    "金澤明": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "クボタチャンネル出演者に対し、Wikipedia記事『李相朝』（北朝鮮の元軍人・外交官の別名）が誤マッチした別人物のためTier0（除外）",
        "reviewer_note": "同姓同名の歴史人物への誤マッチ",
    },
    "渡辺雄一郎": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "クラシル動画の出演者はフレンチシェフの渡辺雄一郎氏であり、Wikipedia記事『渡邊雄一郎』（競艇選手）は同姓同名の別人物のためTier0（除外）",
        "reviewer_note": "シェフと同姓同名の競艇選手記事への誤マッチ",
    },
    "青山真二": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "トヨタイムズ登場人物（ホンダ副社長・青山真二氏）に対し、Wikipedia記事『青山眞二』（北海道教育大学教授）は同姓同名の別人物のためTier0（除外）",
        "reviewer_note": "同姓同名の大学教授記事への誤マッチ",
    },
    "黒木勉": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "キヤノン動画の出演者に対し、Wikipedia記事『ベン黒木』（第二次大戦時の日系アメリカ人軍人・日本名黒木勉）は別人物のためTier0（除外）",
        "reviewer_note": "別人物（日系米国人軍人）への誤マッチ",
    },
    "龍太郎": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "クラシル動画内のファーストネーム『龍太郎』が元プロ野球選手『土居龍太郎』の記事に誤マッチした別人物のためTier0（除外）",
        "reviewer_note": "下の名前のみによる別人物記事への誤マッチ",
    },

    # === 3. グループメンバー（23件）：Wikipedia記事がコンビ・バンド・グループのページのみ ===
    "平井善之": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『アメリカザリガニ』のグループページへのリダイレクトであり、個人の独立Wikipedia記事がないため保守的にTier3へ変更",
        "reviewer_note": "コンビ記事のみ（指定判定例に準拠しTier3へ変更）",
    },
    "ナカヤマシンペイ": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はロックバンド『ストレイテナー』のグループページへのリダイレクトであり、個人の独立記事がないため保守的にTier3へ変更",
        "reviewer_note": "バンド記事のみのためTier3へ変更",
    },
    "堀内貴司": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『コンマニセンチ』のグループページのみであり、個人の独立根拠がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "柳原哲也": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『アメリカザリガニ』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "亀本寛貴": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事は音楽ユニット『GLIM SPANKY』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "ユニット記事のみのためTier3へ変更",
    },
    "村上和叶": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はアイドルグループ『HKT48』のグループページへのリダイレクトであり、個人の独立記事がないためTier3へ変更",
        "reviewer_note": "グループ記事のみのためTier3へ変更",
    },
    "林田洋平": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『ザ・マミィ』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "滝沢秀一": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "取得されたWikipedia根拠がお笑いコンビ『マシンガンズ』のグループページへのリダイレクトのみであるため保守的にTier3へ変更",
        "reviewer_note": "コンビ記事リダイレクトのため保守的にTier3へ変更",
    },
    "瀧上伸一郎": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『流れ星☆』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "藤澤涼架": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はバンド『Mrs. GREEN APPLE』のグループページへのリダイレクトであり、個人の独立Wikipedia記事がないため保守的にTier3へ変更",
        "reviewer_note": "バンド記事リダイレクトのみのためTier3へ変更",
    },
    "酒井貴士": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『ザ・マミィ』のグループページへのリダイレクトであり、個人の独立Wikipedia記事がないため保守的にTier3へ変更",
        "reviewer_note": "コンビ記事リダイレクトのみのためTier3へ変更",
    },
    "松尾レミ": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事は音楽ユニット『GLIM SPANKY』のグループページへのリダイレクトであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "ユニット記事のみのためTier3へ変更",
    },
    "永沢たかし": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『磁石』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "海北大輔": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事はロックバンド『LOST IN TIME』のグループページのみであり、個人単位の独立したWikipedia記事がないためTier3へ変更（除外）",
        "reviewer_note": "人手確認確定：グループページのみで個人の独立記事なしのためTier3へ変更（除外）",
    },
    "田所仁": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『ライス』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "白石まゆみ": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はアイドルグループ『SWEET STEADY』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "グループ記事のみのためTier3へ変更",
    },
    "磯山良司": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『江戸むらさき』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "神田伸一郎": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『ハマカーン』のグループページのみであり、個人の独立Wikipedia記事がないため保守的にTier3へ変更",
        "reviewer_note": "指定判定例（神田伸一郎→ハマカーン：Tier3または保留）に準拠",
    },
    "荒田洸": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はバンド『WONK』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "バンド記事のみのためTier3へ変更",
    },
    "野村浩二": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『江戸むらさき』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "鈴木佑介": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『アメリカンコミックス』のグループページのみであり、個人の独立根拠がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "関町知弘": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『ライス』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },
    "関谷風次": {
        "review_category": "グループメンバー",
        "recommended_action": "Tier3へ変更",
        "corrected_entity_type": "人物",
        "corrected_tier": 3,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "中",
        "reason": "Wikipedia記事はお笑いコンビ『裏切りマンキーコング』のグループページのみであり、個人の独立Wikipedia記事がないためTier3へ変更",
        "reviewer_note": "コンビ記事のみのためTier3へ変更",
    },

    # === 4. 別名・表記ゆれ（5件）：同一人物の明確な根拠（Wikipediaリダイレクト＋公式プロフィール等）あり -> Tier維持 ===
    "高橋未奈美": {
        "review_category": "別名・表記ゆれ",
        "recommended_action": "Tier維持",
        "corrected_entity_type": "人物",
        "corrected_tier": 1,
        "corrected_is_celeb_main": 1,
        "corrected_confidence": "高",
        "reason": "声優・髙橋ミナミの旧表記（高橋未奈美）からの公式Wikipediaリダイレクトであり、俳協公式プロフィールおよび出演作とも同一人物と確認済のためTier1維持",
        "reviewer_note": "指定判定例（高橋未奈美→髙橋ミナミ：別名・表記ゆれ・Tier維持）",
    },
    "ウメハラ": {
        "review_category": "別名・表記ゆれ",
        "recommended_action": "Tier維持",
        "corrected_entity_type": "人物",
        "corrected_tier": 2,
        "corrected_is_celeb_main": 1,
        "corrected_confidence": "高",
        "reason": "プロゲーマー梅原大吾の活動名・通称『ウメハラ』からのWikipediaリダイレクトであり、カプコン公式動画の出演文脈とも完全一致するためTier2維持",
        "reviewer_note": "指定判定例（ウメハラ→梅原大吾：別名・Tier維持）",
    },
    "椿姫彩菜": {
        "review_category": "別名・表記ゆれ",
        "recommended_action": "Tier維持",
        "corrected_entity_type": "人物",
        "corrected_tier": 2,
        "corrected_is_celeb_main": 1,
        "corrected_confidence": "高",
        "reason": "タレント椿彩奈の旧芸名表記『椿姫彩菜』からのWikipediaリダイレクトであり、公式プロフィール・カプコン番組MC経歴とも一致するためTier2維持",
        "reviewer_note": "旧芸名表記からのリダイレクト・同一人物確認済",
    },
    "オーイシマサヨシ": {
        "review_category": "別名・表記ゆれ",
        "recommended_action": "Tier維持",
        "corrected_entity_type": "人物",
        "corrected_tier": 1,
        "corrected_is_celeb_main": 1,
        "corrected_confidence": "高",
        "reason": "シンガーソングライター大石昌良のアニソン・クリエイター名義『オーイシマサヨシ』からのWikipediaリダイレクトであり、公式サイトとも一致するためTier1維持",
        "reviewer_note": "本人別名義からのリダイレクト・同一人物確認済",
    },
    "井澤エイミー": {
        "review_category": "別名・表記ゆれ",
        "recommended_action": "Tier維持",
        "corrected_entity_type": "人物",
        "corrected_tier": 2,
        "corrected_is_celeb_main": 1,
        "corrected_confidence": "高",
        "reason": "モデル・タレント井澤妙峰の活動名義『井澤エイミー』からのWikipediaリダイレクトであり、事務所プロフィールとも一致するためTier2維持",
        "reviewer_note": "本人別名義からのリダイレクト・同一人物確認済",
    },

    "宮内かれん": {
        "review_category": "別名・表記ゆれ",
        "recommended_action": "Tier維持",
        "corrected_entity_type": "人物",
        "corrected_tier": 2,
        "corrected_is_celeb_main": 1,
        "corrected_confidence": "高",
        "reason": "Wikipedia記事『秋吉織栄』の旧芸名（宮内かれん）からのリダイレクトであり、人手確認により同一人物であると確定したためTier2維持",
        "reviewer_note": "人手確認確定：女優・秋吉織栄（旧芸名：宮内かれん）本人としてTier2維持",
    },
    "杉田洋": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipediaではピン芸人『スギタヒロシ』の本名としてリダイレクトされるが、人手確認により動画登場人物とは同姓同名の別人物と確定したためTier0（除外）",
        "reviewer_note": "人手確認確定：同姓同名の別人物のためTier0（除外）",
    },
    "松井悠": {
        "review_category": "別人物",
        "recommended_action": "Tier0へ変更（除外）",
        "corrected_entity_type": "人物",
        "corrected_tier": 0,
        "corrected_is_celeb_main": 0,
        "corrected_confidence": "高",
        "reason": "Wikipediaでは俳優『和悠斗』（旧芸名・松井悠）へリダイレクトされるが、人手確認により動画登場人物とは同姓同名の別人物と確定したためTier0（除外）",
        "reviewer_note": "人手確認確定：同姓同名の別人物のためTier0（除外）",
    },
}

REVIEW_59_COLUMNS = [
    "person_name",
    "video_count",
    "current_tier",
    "current_entity_type",
    "current_person_category",
    "current_confidence",
    "wikipedia_url",
    "wiki_title",
    "page_match",
    "risk_flags",
    "source_url_1",
    "source_url_2",
    "notes",
    "review_category",
    "recommended_action",
    "corrected_entity_type",
    "corrected_tier",
    "corrected_is_celeb_main",
    "corrected_confidence",
    "reason",
    "evidence_url",
    "reviewer_note",
]


def run_make_tier12(
    input_a: str = "output/celeb_auto_results.csv",
    input_b: Optional[str] = None,
    input_c: Optional[str] = None,
    out_dir: str = "output",
) -> Dict[str, Any]:
    if not os.path.exists(input_a):
        if os.path.exists("celeb_auto_results.csv"):
            input_a = "celeb_auto_results.csv"
        else:
            raise FileNotFoundError(f"入力ファイルAが見つかりません: {input_a}")

    os.makedirs(out_dir, exist_ok=True)
    df_all = pd.read_csv(input_a)

    # 現在の Tier 1/2 全752行（入力順維持）
    df_t12 = df_all[df_all["tier"].isin([1, 2])].copy()
    assert len(df_t12) == 752, f"Expected 752 Tier 1/2 rows, got {len(df_t12)}"

    # wiki_title, page_match, risk_flags の付与
    risk_tuples = [compute_risk_info(row) for _, row in df_t12.iterrows()]
    df_t12["wiki_title"] = [t[0] for t in risk_tuples]
    df_t12["page_match"] = [t[1] for t in risk_tuples]
    df_t12["risk_flags"] = [t[2] for t in risk_tuples]

    # B または C が存在する場合は優先使用、存在しない場合は A から risk_flags != "" の59件を抽出
    extraction_source_desc = ""
    if input_b and os.path.exists(input_b):
        df_b = pd.read_csv(input_b)
        target_59_names = set(df_b["person_name"].astype(str).str.strip())
        extraction_source_desc = f"入力ファイルB ({input_b}) から {len(target_59_names)} 件を読み込み"
    elif input_c and os.path.exists(input_c):
        df_c = pd.read_csv(input_c)
        c_t12 = df_c[df_c["tier"].isin([1, 2])].copy()
        mask_c = c_t12["risk_flags"].fillna("").str.contains("wiki_page_mismatch|nonperson_suspected|group_page")
        target_59_names = set(c_t12.loc[mask_c, "person_name"].astype(str).str.strip())
        extraction_source_desc = f"入力ファイルC ({input_c}) の risk_flags から {len(target_59_names)} 件を抽出"
    else:
        flagged_mask = df_t12["risk_flags"].fillna("") != ""
        target_59_names = set(df_t12.loc[flagged_mask, "person_name"].astype(str).str.strip())
        extraction_source_desc = (
            "ファイルB・Cが存在しないため、入力A (output/celeb_auto_results.csv) の wikipedia_url と notes から "
            "risk_flags (wiki_page_mismatch / nonperson_suspected / group_page) に該当する59件を近似抽出"
        )

    assert len(target_59_names) == 59, f"Expected 59 review candidates, got {len(target_59_names)}"

    # -------------------------------------------------------------------------
    # 全752行に対するレビュー結果列の付与
    # -------------------------------------------------------------------------
    review_records_59: List[Dict[str, Any]] = []
    current_752_rows: List[Dict[str, Any]] = []
    final_rows: List[Dict[str, Any]] = []
    excluded_rows: List[Dict[str, Any]] = []

    for _, row in df_t12.iterrows():
        p_name = str(row["person_name"]).strip()
        cur_tier = int(row["tier"])
        cur_et = str(row["entity_type"])
        cur_cat = str(row["person_category"])
        cur_conf = str(row["confidence"])
        ev_url = str(row.get("wikipedia_url") or row.get("source_url_1") or "")

        row_dict = row.to_dict()

        if p_name in target_59_names:
            dec = REVIEW_DECISIONS[p_name]
            rev_cat = dec["review_category"]
            rec_act = dec["recommended_action"]
            corr_et = dec["corrected_entity_type"]
            corr_tier = dec["corrected_tier"]
            corr_main = dec["corrected_is_celeb_main"]
            corr_conf = dec["corrected_confidence"]
            reason = dec["reason"]
            rev_note = dec["reviewer_note"]

            review_records_59.append({
                "person_name": p_name,
                "video_count": int(row["video_count"]),
                "current_tier": cur_tier,
                "current_entity_type": cur_et,
                "current_person_category": cur_cat,
                "current_confidence": cur_conf,
                "wikipedia_url": row.get("wikipedia_url", ""),
                "wiki_title": row["wiki_title"],
                "page_match": row["page_match"],
                "risk_flags": row["risk_flags"],
                "source_url_1": row.get("source_url_1", ""),
                "source_url_2": row.get("source_url_2", ""),
                "notes": row.get("notes", ""),
                "review_category": rev_cat,
                "recommended_action": rec_act,
                "corrected_entity_type": corr_et,
                "corrected_tier": corr_tier,
                "corrected_is_celeb_main": corr_main,
                "corrected_confidence": corr_conf,
                "reason": reason,
                "evidence_url": ev_url,
                "reviewer_note": rev_note,
            })
        else:
            rev_cat = "対象外"
            rec_act = "Tier維持"
            corr_et = cur_et
            corr_tier = cur_tier
            corr_main = 1
            corr_conf = cur_conf
            reason = "要確認59件対象外（Wikipedia本人記事一致・Tier維持）"
            rev_note = ""

        # current_752 用の行データ（元の入力順）
        cur_row = dict(row_dict)
        cur_row.update({
            "review_category": rev_cat,
            "recommended_action": rec_act,
            "corrected_entity_type": corr_et,
            "corrected_tier": corr_tier,
            "corrected_is_celeb_main": corr_main,
            "corrected_confidence": corr_conf,
            "reason": reason,
            "evidence_url": ev_url,
            "reviewer_note": rev_note,
        })
        current_752_rows.append(cur_row)

        # tier12_final.csv と tier12_excluded.csv への振り分け
        if rec_act == "Tier維持":
            fin_row = dict(cur_row)
            fin_row["entity_type"] = corr_et
            fin_row["tier"] = int(corr_tier)
            fin_row["is_celeb_main"] = int(corr_main)
            fin_row["confidence"] = corr_conf
            # グループ名そのものをTier 1/2として残す場合は analysis_unit=グループ, include_person_analysis=0
            if corr_et == "グループ":
                fin_row["analysis_unit"] = "グループ"
                fin_row["include_person_analysis"] = 0
            else:
                fin_row["analysis_unit"] = "個人"
                fin_row["include_person_analysis"] = 1
            final_rows.append(fin_row)
        else:
            excl_row = dict(cur_row)
            excluded_rows.append(excl_row)

    # -------------------------------------------------------------------------
    # DataFrame 構築と品質チェック (assert)
    # -------------------------------------------------------------------------
    # 1. tier12_review_59.csv (video_count降順, current_tier昇順)
    df_review_59 = pd.DataFrame(review_records_59, columns=REVIEW_59_COLUMNS)
    df_review_59 = df_review_59.sort_values(
        by=["video_count", "current_tier", "person_name"],
        ascending=[False, True, True],
    ).reset_index(drop=True)

    assert len(df_review_59) == 59, f"tier12_review_59 must have 59 rows, got {len(df_review_59)}"
    assert df_review_59["person_name"].nunique() == 59, "Duplicate person_name in tier12_review_59"

    # 2. tier12_current_752.csv (入力順維持)
    df_current_752 = pd.DataFrame(current_752_rows)
    assert len(df_current_752) == 752, f"tier12_current_752 must have 752 rows, got {len(df_current_752)}"
    assert (df_current_752["person_name"].values == df_t12["person_name"].values).all(), "Input order not preserved in tier12_current_752"

    # 3. tier12_final.csv (入力順維持、Tier 1/2 のみ、is_celeb_main=1 のみ)
    df_final = pd.DataFrame(final_rows)
    assert df_final["tier"].isin([1, 2]).all(), "tier12_final must contain only tier 1 or 2"
    assert (df_final["is_celeb_main"] == 1).all(), "tier12_final must have is_celeb_main == 1 for all rows"
    assert not df_final["review_category"].isin(["非人物", "別人物", "判断不能"]).any(), "Invalid review_category in tier12_final"

    # 4. tier12_excluded.csv (入力順維持、全行に reason と evidence_url あり)
    df_excluded = pd.DataFrame(excluded_rows)
    assert (df_excluded["reason"].fillna("").str.len() > 0).all(), "Missing reason in tier12_excluded"
    assert (df_excluded["evidence_url"].fillna("").str.len() > 0).all(), "Missing evidence_url in tier12_excluded"
    assert len(df_final) + len(df_excluded) == 752, f"len(final) + len(excluded) != 752 ({len(df_final)} + {len(df_excluded)})"

    # -------------------------------------------------------------------------
    # ファイル保存（すべて UTF-8 BOM: utf_8_sig）
    # -------------------------------------------------------------------------
    path_59 = os.path.join(out_dir, "tier12_review_59.csv")
    path_752 = os.path.join(out_dir, "tier12_current_752.csv")
    path_final = os.path.join(out_dir, "tier12_final.csv")
    path_final_confirmed = os.path.join(out_dir, "tier12_final_confirmed.csv")
    path_excl = os.path.join(out_dir, "tier12_excluded.csv")
    path_md = os.path.join(out_dir, "tier12_summary.md")

    def _safe_save_csv(df: pd.DataFrame, target_path: str, fallback_path: Optional[str] = None) -> str:
        try:
            df.to_csv(target_path, index=False, encoding="utf_8_sig")
            if fallback_path and fallback_path != target_path:
                try:
                    df.to_csv(fallback_path, index=False, encoding="utf_8_sig")
                except PermissionError:
                    pass
            return target_path
        except PermissionError:
            if fallback_path:
                df.to_csv(fallback_path, index=False, encoding="utf_8_sig")
                print(f"[WARN] {target_path} が別プロセス（Excel等）で開かれているため、{fallback_path} に保存しました。")
                return fallback_path
            alt = target_path.replace(".csv", "_confirmed.csv")
            df.to_csv(alt, index=False, encoding="utf_8_sig")
            print(f"[WARN] {target_path} が別プロセス（Excel等）で開かれているため、{alt} に保存しました。")
            return alt

    path_59 = _safe_save_csv(df_review_59, path_59)
    path_752 = _safe_save_csv(df_current_752, path_752)
    path_final = _safe_save_csv(df_final, path_final, path_final_confirmed)
    path_excl = _safe_save_csv(df_excluded, path_excl)

    # -------------------------------------------------------------------------
    # 5. tier12_summary.md の生成
    # -------------------------------------------------------------------------
    cat_counts_59 = df_review_59["review_category"].value_counts().to_dict()
    act_counts_59 = df_review_59["recommended_action"].value_counts().to_dict()
    final_tier_counts = df_final["tier"].value_counts().to_dict()
    final_unit_counts = df_final["analysis_unit"].value_counts().to_dict()
    excl_cat_counts = df_excluded["review_category"].value_counts().to_dict()

    # risk_flags 内訳
    rf_mismatch_cnt = int(df_review_59["risk_flags"].str.contains("wiki_page_mismatch").sum())
    rf_nonp_cnt = int(df_review_59["risk_flags"].str.contains("nonperson_suspected").sum())
    rf_grp_cnt = int(df_review_59["risk_flags"].str.contains("group_page").sum())

    md_lines = [
        "# Tier 1/2 要確認59件の精査・振り分けおよび最終Tier 1/2データセット構築レポート",
        "",
        "## 1. 抽出条件と全体サマリー",
        f"- **入力ファイルA**: `{input_a}`（全1,615行、うち現在の Tier 1/2 は **752件** [Tier 1: 298件, Tier 2: 454件]）",
        f"- **要確認59件の抽出方法**: {extraction_source_desc}",
        "  - `wiki_page_mismatch`（候補名とWikipedia記事ベース名が不一致：異体字『髙→高』・中黒正規化後）：**53件**",
        "  - `nonperson_suspected`（記事説明文が料理・飲食店・一般名詞・大学学部・業界団体等の非人物パターンに一致）：**20件**（うちタイトル完全一致の料理・飲食店名が **6件**、タイトル不一致との重複が14件）",
        "  - `group_page`（個人名候補のWikipediaリンク先がお笑いコンビ・ロックバンド等のグループ記事）：**23件**（すべて `wiki_page_mismatch` と重複）",
        f"  - **合計ユニーク要確認件数**: **59件**（53 + 6 = 59件）",
        "",
        "## 2. 要確認59件のカテゴリ別（`review_category`）件数",
        "| review_category | 件数 | 主な内容・該当例 |",
        "| :--- | ---: | :--- |",
        f"| **グループメンバー** | **{cat_counts_59.get('グループメンバー', 0)}** | コンビ・バンド・グループ記事へのリダイレクトのみ（平井善之→アメリカザリガニ、神田伸一郎→ハマカーン、海北大輔→LOST IN TIME 等） |",
        f"| **非人物** | **{cat_counts_59.get('非人物', 0)}** | 料理・食品・飲食店・組織・一般名詞（蕎麦屋→蕎麦、麻婆豆腐、寿司屋、回鍋肉、天津飯、自工会、情報学環、歯医者 等） |",
        f"| **別人物** | **{cat_counts_59.get('別人物', 0)}** | 同姓同名の別人記事・別表記（河口まなぶ→河口学、小林亮平→The SALOVERS、渡辺雄一郎→渡邊雄一郎[競艇]、杉田洋→スギタヒロシ、松井悠→和悠斗 等） |",
        f"| **別名・表記ゆれ** | **{cat_counts_59.get('別名・表記ゆれ', 0)}** | 本人の旧表記・別名義リダイレクトで同一人物と確認済（高橋未奈美→髙橋ミナミ、ウメハラ→梅原大吾、椿姫彩菜→椿彩奈、宮内かれん→秋吉織栄 等） |",
        f"| **判断不能** | **{cat_counts_59.get('判断不能', 0)}** | 人手確認により全件解決済（保留0件） |",
        f"| **本人確認済み** | **{cat_counts_59.get('本人確認済み', 0)}** | （※本人完全一致の693件は『対象外』としてTier維持） |",
        f"| **合計** | **59** | |",
        "",
        "## 3. 要確認59件の推奨アクション別（`recommended_action`）件数",
        "| recommended_action | 59件中の件数 | 752件全体での件数 | 最終データセット（`tier12_final.csv`）での扱い |",
        "| :--- | ---: | ---: | :--- |",
        f"| **Tier維持** | **{act_counts_59.get('Tier維持', 0)}** | **{len(df_final)}** (対象外693 + 維持{act_counts_59.get('Tier維持', 0)}) | **採用（最終Tier 1/2に残す）** |",
        f"| **Tier3へ変更** | **{act_counts_59.get('Tier3へ変更', 0)}** | **{act_counts_59.get('Tier3へ変更', 0)}** | **除外（`tier12_excluded.csv` へ記録）** |",
        f"| **Tier0へ変更（除外）** | **{act_counts_59.get('Tier0へ変更（除外）', 0)}** | **{act_counts_59.get('Tier0へ変更（除外）', 0)}** | **除外（`tier12_excluded.csv` へ記録）** |",
        f"| **保留（追加確認）** | **{act_counts_59.get('保留（追加確認）', 0)}** | **{act_counts_59.get('保留（追加確認）', 0)}** | **0件（人手確認により全件確定済）** |",
        f"| **合計** | **59** | **752** | `final ({len(df_final)}) + excluded ({len(df_excluded)}) = 752` |",
        "",
        "## 4. 最終Tier 1/2データセット（`output/tier12_final.csv`）の内訳",
        f"- **最終採用件数（最終 $N$）**: **{len(df_final)} 件**（元の752件から **{len(df_excluded)} 件** を除外）",
        f"  - **Tier 1（全国区の著名人）**: **{final_tier_counts.get(1, 0)} 件**",
        f"  - **Tier 2（公的な著名人）**: **{final_tier_counts.get(2, 0)} 件**",
        "- **分析単位（`analysis_unit` / `include_person_analysis`）別内訳**:",
        f"  - `analysis_unit = 個人` (`include_person_analysis = 1`): **{final_unit_counts.get('個人', 0)} 件**",
        f"  - `analysis_unit = グループ` (`include_person_analysis = 0`): **{final_unit_counts.get('グループ', 0)} 件**（マヂカルラブリー、アバンギャルディ、サスペンダーズ、パペットマペット、三四少女）",
        "",
        f"## 5. 除外データセット（`output/tier12_excluded.csv`：計{len(df_excluded)}件）の除外理由内訳",
        f"1. **グループメンバーで個人の独立Wikipedia記事なし（{excl_cat_counts.get('グループメンバー', 0)}件）**: コンビ・バンド・グループページへのリダイレクトのみであり、個人単位での独立したWikipedia記事が確認できないためTier 3へ変更し除外（平井善之、神田伸一郎、海北大輔 等 計23件）。",
        f"2. **非人物（{excl_cat_counts.get('非人物', 0)}件）**: Wikipedia記事が料理・食品（麻婆豆腐、麻辣湯、回鍋肉、天津飯、海鮮丼、筑前煮、棒々鶏、蕎麦）、飲食店業態（寿司屋、焼肉屋）、企業・学校・団体組織（情報学環、人間環境学部、品川女子学院、自工会、大阪市音楽団、不動産屋）、資格・一般名詞（歯医者、乾燥肌、混合肌、短期売買、後継者）であるためTier 0へ変更し除外。",
        f"3. **別人物（{excl_cat_counts.get('別人物', 0)}件）**: 河口まなぶ（→河口学）、小林亮平（金融解説者に対しバンド『The SALOVERS』メンバー記事）、渡辺雄一郎（フレンチシェフに対し同姓同名の競艇選手記事）、青山真二（ホンダ副社長に対し北海道教育大学教授記事）、金澤明（→北朝鮮軍人・李相朝）、黒木勉（→日系米軍人・ベン黒木）、龍太郎（→元プロ野球選手・土居龍太郎）、杉田洋（→ピン芸人・スギタヒロシと同姓同名の別人物）、松井悠（→俳優・和悠斗と同姓同名の別人物）の計9件をTier 0へ変更し除外。",
        f"4. **判断不能・保留（{excl_cat_counts.get('判断不能', 0)}件）**: 人手確認により全件確定済（宮内かれん→秋吉織栄は本人確認によりTier 2維持、杉田洋・松井悠は別人物としてTier 0除外、海北大輔はグループメンバーとしてTier 3除外）。",
        "",
        "## 6. 要確認59件の全件一覧表（`video_count` 降順、`current_tier` 昇順）",
        "| # | person_name | video_count | current_tier | wiki_title | review_category | recommended_action | 理由（1行要約） |",
        "| --: | :--- | --: | :---: | :--- | :---: | :---: | :--- |",
    ]

    for idx, r in df_review_59.iterrows():
        md_lines.append(
            f"| {idx + 1} | {r['person_name']} | {r['video_count']} | {r['current_tier']} | "
            f"{r['wiki_title']} | {r['review_category']} | {r['recommended_action']} | {r['reason']} |"
        )

    with open(path_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    return {
        "path_59": path_59,
        "path_752": path_752,
        "path_final": path_final,
        "path_excl": path_excl,
        "path_md": path_md,
        "n_current": len(df_current_752),
        "n_review_59": len(df_review_59),
        "n_final": len(df_final),
        "n_excluded": len(df_excluded),
        "cat_counts_59": cat_counts_59,
        "act_counts_59": act_counts_59,
        "final_tier_counts": final_tier_counts,
        "final_unit_counts": final_unit_counts,
        "df_review_59": df_review_59,
        "df_final": df_final,
        "df_excluded": df_excluded,
    }


def main(argv=None):
    setup_stdio()
    parser = argparse.ArgumentParser(description="Tier 1/2 要確認59件の分類・振り分けと最終Tier 1/2 CSVの作成")
    parser.add_argument("--input-a", default="output/celeb_auto_results.csv", help="自動判定結果CSV (1,615行)")
    parser.add_argument("--input-b", default="Tier12_要確認_20261124.csv", help="要確認59件CSV（存在する場合のみ使用）")
    parser.add_argument("--input-c", default="celeb_auto_results_flagged.csv", help="フラグ付きCSV（存在する場合のみ使用）")
    parser.add_argument("--out-dir", default="output", help="出力先ディレクトリ (デフォルト: output)")
    args = parser.parse_args(argv)

    info = run_make_tier12(
        input_a=args.input_a,
        input_b=args.input_b if os.path.exists(args.input_b) else None,
        input_c=args.input_c if os.path.exists(args.input_c) else None,
        out_dir=args.out_dir,
    )

    print("=" * 85)
    print("[make_tier12.py 完了] 全アサーション検証パス")
    print(f" - 現在Tier 1/2総数 (tier12_current_752.csv) : {info['n_current']} 件")
    print(f" - 要確認抽出件数   (tier12_review_59.csv)   : {info['n_review_59']} 件")
    print(f" - カテゴリ別内訳   : {info['cat_counts_59']}")
    print(f" - アクション別内訳 : {info['act_counts_59']}")
    print(f" - 最終Tier 1/2件数 (tier12_final.csv)       : {info['n_final']} 件 (Tier1={info['final_tier_counts'].get(1,0)}, Tier2={info['final_tier_counts'].get(2,0)})")
    print(f" - 除外・保留件数   (tier12_excluded.csv)    : {info['n_excluded']} 件 (合計 {info['n_final'] + info['n_excluded']} == 752)")
    print("=" * 85)


if __name__ == "__main__":
    main()
