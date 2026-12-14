#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
label_video_features.py
全通常動画データのCSVを読み込み、動画レベルの0/1フラグ（4変数: is_series, is_staff, is_celeb, has_timestamp）
を自動判定・追加して youtube_31channels_videos_labeled.csv として新規保存するスクリプト
"""

import os
import sys
import io
import re
import glob
import pandas as pd

# Windowsコンソール文字化け防止
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if sys.stderr.encoding != 'utf-8':
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# 1. is_series 判定用正規表現（大文字小文字区別なし）
SERIES_REGEX = re.compile(
    r'(vol\.|第\s*[0-9０-９一二三四五六七八九十]+\s*(回|弾|話)|#\s*[0-9]+|【[^】]+(シリーズ|解説|講座|レッスン|特集)】|前編|後編|part\s*[0-9]+)',
    re.IGNORECASE
)

# 2. is_staff 判定用キーワードリスト
STAFF_KEYWORDS = [
    '社員', '開発者', 'スタッフ', '担当者', 'エンジニア', '職人', '現場',
    '開発秘話', '密着', '試乗インプレッション', 'インストラクター', '社員紹介', '工場', '研究員'
]

# 3. is_celeb 判定用リスト（celeb_review_candidates.csv から構築した CELEB_LIST を使用）
try:
    from celeb_list_template import CELEB_LIST as CELEB_KEYWORDS
except ImportError:
    from update_is_celeb_all import CELEB_LIST as CELEB_KEYWORDS

# 4. has_timestamp フォールバック判定用正規表現
TIMESTAMP_REGEX = re.compile(r'(?:\d{1,2}:)?\d{1,2}:\d{2}')


def find_target_csv() -> str:
    """
    youtube_31channels_all_videos.csv を優先し、存在しない場合は最新の全動画CSVを自動検出する
    """
    default_file = "youtube_31channels_all_videos.csv"
    if os.path.exists(default_file):
        return default_file

    candidates = [
        f for f in glob.glob("*.csv")
        if ("all_videos" in f or "31channels" in f) and f != "youtube_31channels_videos_labeled.csv"
    ]
    if not candidates:
        raise FileNotFoundError("対象となる全動画CSVファイルが見つかりません。")
    candidates.sort(key=lambda x: os.path.getmtime(x), reverse=True)
    return candidates[0]


def main():
    input_csv = find_target_csv()
    print(f"読み込みファイル: {input_csv}")

    df = pd.read_csv(input_csv)
    total_videos = len(df)

    # 欠損値を空文字として扱う
    titles = df['title'].fillna('').astype(str)
    descriptions = df['description'].fillna('').astype(str)
    combined_texts = titles + ' ' + descriptions

    # 1. is_series: タイトルに正規表現パターンが含まれるか
    df['is_series'] = titles.apply(lambda t: 1 if SERIES_REGEX.search(t) else 0)

    # 2. is_staff: タイトルまたは概要欄にSTAFF_KEYWORDSが含まれるか
    staff_pattern = re.compile('|'.join(re.escape(k) for k in STAFF_KEYWORDS))
    df['is_staff'] = combined_texts.apply(lambda txt: 1 if staff_pattern.search(txt) else 0)

    # 3. is_celeb: タイトルまたは概要欄にCELEB_KEYWORDSが含まれるか
    celeb_pattern = re.compile('|'.join(re.escape(k) for k in CELEB_KEYWORDS))
    df['is_celeb'] = combined_texts.apply(lambda txt: 1 if celeb_pattern.search(txt) else 0)

    # 4. has_timestamp: 既存列があれば維持、なければ概要欄から判定
    if 'has_timestamp' in df.columns:
        df['has_timestamp'] = df['has_timestamp'].fillna(0).astype(int)
    else:
        df['has_timestamp'] = descriptions.apply(
            lambda d: 1 if len(TIMESTAMP_REGEX.findall(d)) >= 2 else 0
        )

    output_csv = "youtube_31channels_videos_labeled.csv"
    df.to_csv(output_csv, index=False, encoding='utf_8_sig')

    print(f"保存完了: {output_csv}")
    print("=" * 65)
    print(f"【総動画件数】: {total_videos:,} 件")
    print("=" * 65)
    print("【各0/1フラグの「1」判定件数および割合】")

    flag_cols = [
        ('is_series', 'シリーズ動画 (is_series)'),
        ('is_staff', '社員・開発者出演 (is_staff)'),
        ('is_celeb', 'タレント・著名人起用 (is_celeb)'),
        ('has_timestamp', 'チャプター・タイムスタンプ有 (has_timestamp)')
    ]

    for col, label in flag_cols:
        count_one = int((df[col] == 1).sum())
        pct = (count_one / total_videos * 100.0) if total_videos > 0 else 0.0
        print(f" - {label}: {count_one:,} 件 ({pct:.2f}%)")
    print("=" * 65)


if __name__ == '__main__':
    main()
