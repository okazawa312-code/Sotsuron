#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_dataset_with_elapsed_days.py
結合済みデータセット（merged_multilevel_dataset.csv）を読み込み、
元のレコード数を一切落とさずに動画公開後の経過日数（days_elapsed）および
その対数変換（log_days_elapsed）を追加して dataset_with_elapsed_days.csv として新規保存するスクリプト。
"""

import os
import sys
import io
import glob
import numpy as np
import pandas as pd

# Windowsコンソール文字化け防止
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if sys.stderr.encoding != 'utf-8':
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


def find_merged_csv() -> str:
    """
    merged_multilevel_dataset.csv を優先し、存在しない場合は最新のマージ済みCSVを自動検出する
    """
    default_file = "merged_multilevel_dataset.csv"
    if os.path.exists(default_file):
        return default_file

    candidates = [
        f for f in glob.glob("*merged*.csv")
        if f != "dataset_with_elapsed_days.csv"
    ]
    if candidates:
        candidates.sort(key=lambda x: os.path.getmtime(x), reverse=True)
        return candidates[0]

    raise FileNotFoundError("結合済みデータセットCSV（merged_multilevel_dataset.csv）が見つかりません。")


def detect_publish_date_col(df: pd.DataFrame) -> str:
    """
    動画の公開日時を示す列を自動検出する
    """
    candidates = ['published_at', 'publish_date', 'publishedAt', 'upload_date', 'published']
    for col in candidates:
        if col in df.columns:
            return col
    for col in df.columns:
        if any(k in col.lower() for k in ['publish', 'upload', 'date', 'time']):
            return col
    raise KeyError("公開日時を示すカラムが見つかりません。")


def main():
    input_csv = find_merged_csv()
    df = pd.read_csv(input_csv)
    orig_rows, orig_cols = df.shape

    print("=" * 80)
    print("経過日数追加スクリプト (build_dataset_with_elapsed_days.py) 実行開始")
    print("=" * 80)
    print(f"【1. 読み込み元データ情報】")
    print(f" - 読み込みファイル名 : {input_csv}")
    print(f" - 元の行数・列数     : {orig_rows:,} 行 × {orig_cols} 列")
    print(f" - 元のカラム一覧     : {list(df.columns)}")

    # 公開日時列の自動検出とパース
    pub_col = detect_publish_date_col(df)
    pub_dt = pd.to_datetime(df[pub_col], utc=True, errors='coerce')

    # スナップショット・取得日時列の有無を確認、なければデータセット内の最大公開日時を基準日時に設定
    snapshot_cols = [c for c in df.columns if any(k in c.lower() for k in ['fetched_at', 'snapshot', 'collected_at', 'scraped_at'])]
    if snapshot_cols:
        ref_col = snapshot_cols[0]
        base_dt = pd.to_datetime(df[ref_col], utc=True, errors='coerce')
        base_dt_desc = f"データ内の取得日時列 '{ref_col}'"
    else:
        max_pub_dt = pub_dt.max()
        base_dt = max_pub_dt
        base_dt_desc = f"データセット内の最大公開日時 (max({pub_col}) = {max_pub_dt.isoformat()})"

    print(f"\n【2. 経過日数（days_elapsed）算出の定義】")
    print(f" - 使用した公開日時列 : '{pub_col}'")
    print(f" - 設定した基準日時   : {base_dt_desc}")
    print(f" - 計算式             : (基準日時 - {pub_col}).dt.total_seconds() / 86400.0")

    # 経過日数（日単位・小数点第4位まで保持）の算出
    raw_days_elapsed = (base_dt - pub_dt).dt.total_seconds() / 86400.0

    # パース失敗（NaN）やマイナス値のチェック
    nan_mask = raw_days_elapsed.isna()
    neg_mask = raw_days_elapsed < 0
    nan_count = int(nan_mask.sum())
    neg_count = int(neg_mask.sum())

    print(f"\n【3. 異常値・欠損値チェック（行削除は行わず全行保持）】")
    print(f" - 公開日時パース失敗 (NaN) 件数 : {nan_count:,} 件")
    if nan_count > 0:
        print("   [該当例]:")
        print(df.loc[nan_mask, ['channel_name', 'video_id', pub_col]].head(5).to_string(index=False))

    print(f" - 経過日数がマイナス (< 0) 件数 : {neg_count:,} 件")
    if neg_count > 0:
        print("   [該当例（0未満は0.0に補正して保持）]:")
        print(df.loc[neg_mask, ['channel_name', 'video_id', pub_col]].head(5).to_string(index=False))

    # 0未満がある場合は0にクリップ（NaNはNaNのまま残す）し、log_days_elapsed も作成
    df['days_elapsed'] = np.where(raw_days_elapsed.isna(), np.nan, np.maximum(raw_days_elapsed, 0.0)).round(4)
    df['log_days_elapsed'] = np.where(df['days_elapsed'].isna(), np.nan, np.log1p(df['days_elapsed'])).round(6)

    # 基本統計量の算出
    s = df['days_elapsed']
    valid_cnt = int(s.notna().sum())
    missing_cnt = int(s.isna().sum())
    min_val = float(s.min()) if valid_cnt > 0 else np.nan
    med_val = float(s.median()) if valid_cnt > 0 else np.nan
    mean_val = float(s.mean()) if valid_cnt > 0 else np.nan
    std_val = float(s.std()) if valid_cnt > 0 else np.nan
    q25_val = float(s.quantile(0.25)) if valid_cnt > 0 else np.nan
    q75_val = float(s.quantile(0.75)) if valid_cnt > 0 else np.nan
    max_val = float(s.max()) if valid_cnt > 0 else np.nan

    print(f"\n【4. days_elapsed（動画公開後の経過日数）の基本統計量】")
    print(f" - 有効件数 (Count)   : {valid_cnt:,} 件")
    print(f" - 欠損件数 (Missing) : {missing_cnt:,} 件")
    print(f" - 最小値 (Min)       : {min_val:,.2f} 日")
    print(f" - 第1四分位 (25%)    : {q25_val:,.2f} 日")
    print(f" - 中央値 (Median)    : {med_val:,.2f} 日 (約 {med_val / 365.25:.2f} 年)")
    print(f" - 平均値 (Mean)      : {mean_val:,.2f} 日 (約 {mean_val / 365.25:.2f} 年 / 標準偏差: {std_val:,.2f} 日)")
    print(f" - 第3四分位 (75%)    : {q75_val:,.2f} 日")
    print(f" - 最大値 (Max)       : {max_val:,.2f} 日 (約 {max_val / 365.25:.2f} 年)")

    # 保存
    output_csv = "dataset_with_elapsed_days.csv"
    df.to_csv(output_csv, index=False, encoding='utf_8_sig')
    new_rows, new_cols = df.shape

    print("\n" + "=" * 80)
    print(f"【5. 保存完了】")
    print(f" - 出力ファイル名     : {output_csv}")
    print(f" - 保存後の行数・列数 : {new_rows:,} 行 × {new_cols} 列 (元の {orig_rows:,} 行を100%保持)")
    print("=" * 80)

    print("\n【先頭5行プレビュー（主要列＋追加した days_elapsed, log_days_elapsed）】")
    preview_cols = [
        'channel_name', 'video_id', 'title', pub_col,
        'days_elapsed', 'log_days_elapsed',
        'views', 'like_rate', 'comment_rate'
    ]
    print(df[preview_cols].head(5).to_string(index=False))


if __name__ == '__main__':
    main()
