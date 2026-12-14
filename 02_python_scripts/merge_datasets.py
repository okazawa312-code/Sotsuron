#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
merge_datasets.py
動画レベルCSV（youtube_31channels_videos_labeled.csv）と
チャンネルマスターCSV（卒研_YouTube31チャンネル_マスター表 - Untitled (1).csv）を
左外部結合（left join）し、merged_multilevel_dataset.csv を生成するスクリプト
"""

import os
import sys
import io
import glob
import pandas as pd

# Windowsコンソール文字化け防止
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if sys.stderr.encoding != 'utf-8':
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# ハンドル（@付き・なし両方対応）およびマスター表のチャンネル名から channel_id への対応辞書
HANDLE_TO_CHANNEL_ID = {
    '@pola1697': 'UCSmF04wJyi5tVLsLD4TPNCQ',
    '@toyotatimes': 'UCg621ZS-iKFLWLbXcSBG5mw',
    '@mujihouse': 'UCEEOLt873ILRjhvLS9dVsow',
    '@NintendoJP': 'UCkH3CcMfqww9RsZvPRPkAJA',
    '@SHISEIDOofficial': 'UCrgHdSQWAXEv1QZpzgrJHnA',
    '@Kurashiru': 'UCE40kwov-UdhGikwAowjAAQ',
    '@MatsuiSecurities': 'UCS5dVIXy8SYcIMWRmEI-_3A',
    'UC87ZbnzgePsVPdwxgq8LJnA': 'UC87ZbnzgePsVPdwxgq8LJnA',
    'UC6VMAKzjWKDzeI4iJkY0knw': 'UC6VMAKzjWKDzeI4iJkY0knw',
    '@Sky_Inc.': 'UCGqXZC6TQPTDHbWfn3piU-g',
    '@Sky_Co_Ltd': 'UCGqXZC6TQPTDHbWfn3piU-g',
    '@PanasonicLumixVideo': 'UCxSt5kmZG3dNXsBJqtzIKmQ',
    '@SHARParchive': 'UCyO-5z7HgokQwzdniinnngA',
    '@CanonMarketingJapan': 'UC-QwEsnc_f8JEboR-jwLLpQ',
    '@yamahajp': 'UCKoYY3_jBIos-PjFkLodEeg',
    '@LIXILcorporation': 'UCYX8qRBY9j5ucJbxFU5YB-w',
    '@DCM01': 'UCp0s5O3wb2-hCwnHG3XAh-g',
    '@biccamera_ch': 'UC2c0mrWsOLts3U9Z44oXH-w',
    '@HondaJPPR': 'UC74rufV9sOK7FbiOuGAUfBA',
    '@SUBARUOnTube': 'UCkNlok-TO43_Zlv7_29MvKw',
    '@JR-qb6su': 'UCioFlMsGwVfA-uWnn0ZWo_Q',
    '@JAL-official': 'UC866LucISVOcPmrK2kvx2hg',
    '@TheKubotaChannel': 'UCv_2D7OLERLbe8HXau1Qm3w',
    '@FujitsuOfficial_Japan': 'UCNm5YJ7fkmt0b0z_hiwTwQg',
    '@SoftBankBiz': 'UC0nFKe_NyHM5UUQ5J40ktHA',
    '@DaiwaGroup': 'UCGRSKDVhIIV3sIq2N1VFDXg',
    '@capcom': 'UCyuEAZQzRqhcaLZvQd9ZUNA',
    '@sanriojapan': 'UCq3QYqi71H9E55DBmyu14Zw',
    '@KDDIofficial': 'UCfcDUY22naURLRYKSbrEb9Q',
    '@RakutenOfficial': 'UCFqXMb9hQRELD6WEZzsEVpw',
    '@JR-bw6px': 'UCV4Z0AHcUU88raC5NENFglg',
    '@yamato_transport': 'UCSayTHeqUt6typ_HEcrBQFA',
}

MASTER_COLS = [
    '業界',
    '従業員数（対数）',
    'チャンネル開設月数',
    '登録者数（対数）',
    '投稿頻度（月毎）'
]


def find_master_csv() -> str:
    """
    カレントディレクトリまたはDownloadsフォルダからチャンネルマスターCSVを自動検出する
    """
    preferred_names = [
        "卒研_YouTube31チャンネル_マスター表 - Untitled (1).csv",
        r"c:\Users\ibore\Downloads\卒研_YouTube31チャンネル_マスター表 - Untitled (1).csv",
    ]
    for path in preferred_names:
        if os.path.exists(path):
            return path

    candidates = [f for f in glob.glob("*マスター*.csv") or glob.glob("*master*.csv")]
    if candidates:
        candidates.sort(key=lambda x: os.path.getmtime(x), reverse=True)
        return candidates[0]

    raise FileNotFoundError("チャンネルマスターCSVファイルが見つかりません。")


def resolve_master_channel_id(row: pd.Series, name_to_id: dict) -> str:
    """
    マスターCSVの行から動画CSVの channel_id (UC...) を解決する
    1. すでに channel_id 列または UC から始まるIDがあればそれを使用
    2. ハンドル (@...) から対応付け辞書で解決
    3. チャンネル名（完全一致・部分一致）で解決
    """
    if 'channel_id' in row and pd.notna(row['channel_id']):
        val = str(row['channel_id']).strip()
        if val.startswith('UC'):
            return val

    id_or_handle = str(row.get('チャンネルID / ハンドル', '')).strip()
    if id_or_handle.startswith('UC'):
        return id_or_handle

    if id_or_handle in HANDLE_TO_CHANNEL_ID:
        return HANDLE_TO_CHANNEL_ID[id_or_handle]

    # 大文字小文字を無視したハンドル照合
    lower_map = {k.lower(): v for k, v in HANDLE_TO_CHANNEL_ID.items()}
    if id_or_handle.lower() in lower_map:
        return lower_map[id_or_handle.lower()]

    # チャンネル名による照合
    ch_name = str(row.get('チャンネル名', '')).strip()
    if ch_name in name_to_id:
        return name_to_id[ch_name]
    for v_name, cid in name_to_id.items():
        if ch_name and (ch_name in v_name or v_name in ch_name):
            return cid

    return ''


def main():
    video_csv = "youtube_31channels_videos_labeled.csv"
    if not os.path.exists(video_csv):
        raise FileNotFoundError(f"動画レベルCSVが見つかりません: {video_csv}")

    master_csv = find_master_csv()
    print(f"動画CSV読み込み     : {video_csv}")
    print(f"マスターCSV読み込み : {master_csv}")

    df_videos = pd.read_csv(video_csv)
    df_master = pd.read_csv(master_csv)

    # 動画CSVの channel_name -> channel_id 辞書を作成
    name_to_id = (
        df_videos[['channel_name', 'channel_id']]
        .drop_duplicates()
        .set_index('channel_name')['channel_id']
        .to_dict()
    )

    # マスターCSV側に結合キー channel_id (UC...) を付与
    df_master['channel_id'] = df_master.apply(lambda r: resolve_master_channel_id(r, name_to_id), axis=1)

    # 重複する不要列（No., チャンネル名, チャンネルID / ハンドル, URL 等）を除外し、
    # channel_id とマスター固有の5列のみに整理して左外部結合
    available_master_cols = [c for c in MASTER_COLS if c in df_master.columns]
    df_master_clean = df_master[['channel_id'] + available_master_cols].drop_duplicates(subset=['channel_id'])

    df_merged = pd.merge(df_videos, df_master_clean, on='channel_id', how='left')

    # --- 結合結果の検証 ---
    print("\n" + "=" * 70)
    print("【結合結果の検証ログ】")
    print("=" * 70)
    orig_len = len(df_videos)
    merged_len = len(df_merged)
    is_same_len = (orig_len == merged_len)
    print(f"1. 行数一致確認: 元動画CSV = {orig_len:,} 行 | 結合後 = {merged_len:,} 行 -> {'一致 (OK)' if is_same_len else '不一致 (NG)'}")

    print("\n2. マスターCSV由来カラムの欠損値（NaN）チェック:")
    any_nan = False
    for col in available_master_cols:
        nan_count = int(df_merged[col].isna().sum())
        if nan_count > 0:
            any_nan = True
        print(f"   - {col}: 欠損 {nan_count:,} 件")

    if any_nan:
        print("\n3. 【警告】結合漏れ（NaN）が発生しているチャンネル一覧:")
        nan_rows = df_merged[df_merged[available_master_cols].isna().any(axis=1)]
        nan_summary = nan_rows.groupby(['channel_id', 'channel_name']).size().reset_index(name='nan_video_count')
        print(nan_summary.to_string(index=False))
    else:
        print("\n3. 結合漏れチャンネルチェック: 結合漏れ（NaN）は 0 件です（全31チャンネル完全一致）。")

    # 保存
    output_csv = "merged_multilevel_dataset.csv"
    df_merged.to_csv(output_csv, index=False, encoding='utf_8_sig')
    print("\n" + "=" * 70)
    print(f"保存完了: {output_csv} (全 {len(df_merged):,} 行 × {len(df_merged.columns)} 列)")
    print("=" * 70)

    print("\n【全カラム名一覧（全 {} 列）】".format(len(df_merged.columns)))
    for i, col in enumerate(df_merged.columns, 1):
        print(f"  {i:02d}. {col}")

    print("\n【先頭5行プレビュー（主要列＋マスター結合列）】")
    preview_cols = [
        'channel_name', 'channel_id', 'video_id', 'title',
        'views', 'likes', 'comments',
        'is_series', 'is_staff', 'is_celeb', 'has_timestamp'
    ] + available_master_cols
    print(df_merged[preview_cols].head(5).to_string(index=False))


if __name__ == '__main__':
    main()
