#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_clean_multilevel_dataset.py
確定有名人リストCSV（tier12_final_confirmed_3.csv / tier12_final_confirmed.csv）と
全31チャンネルの動画データセットCSV（dataset_celeb_updated.csv 等）を読み込み、
確定した有名人マスタ（全699件）に基づいて is_celeb を再判定した上で、
マルチレベル分析にそのまま投入できる綺麗な最終データセットCSV
「dataset_celeb_final_clean.csv」（utf_8_sig）を作成・出力するスクリプト。
"""

import os
import sys
import io
import re
import glob
import unicodedata
from collections import Counter
import numpy as np
import pandas as pd

# Windowsコンソール文字化け防止
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def normalize_text(text: object) -> str:
    """Unicode NFKC正規化と前後空白除去"""
    if text is None or pd.isna(text):
        return ""
    return unicodedata.normalize("NFKC", str(text)).strip()


def detect_celeb_master_csv() -> str:
    """確定有名人リストCSVを優先順で自動検出"""
    candidates = [
        "tier12_final_confirmed_3.csv",
        "output/tier12_final_confirmed_3.csv",
        "data/tier12_final_confirmed_3.csv",
        "tier12_final_confirmed.csv",
        "output/tier12_final_confirmed.csv",
        "tier12_final.csv",
        "output/tier12_final.csv",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    raise FileNotFoundError("確定有名人リストCSV (tier12_final_confirmed_3.csv / tier12_final_confirmed.csv) が見つかりません。")


def detect_video_dataset_csv() -> str:
    """全31チャンネルの動画データセットCSVを優先順で自動検出"""
    candidates = [
        "dataset_celeb_updated.csv",
        "dataset_with_elapsed_days.csv",
        "dataset_with_celeb_flag.csv",
        "merged_multilevel_dataset.csv",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    raise FileNotFoundError("動画データセットCSV (dataset_celeb_updated.csv 等) が見つかりません。")


# 自社経営陣の除外ルール（安全弁）
# person_category == '経営者' のうち、当該企業の公式チャンネル自身の動画に出現する自社経営陣・関係経営陣
# （他社チャンネルへのゲスト出演は有効とし、当該チャンネルの動画に限り is_celeb 判定から除外）
OWN_CHANNEL_EXEC_EXCLUSIONS = {
    "トヨタイムズ": {"内山田竹志", "大野耐一"},
    "本田技研工業株式会社 (Honda)": {"三部敏宏", "藤野道格"},
    "LIXIL Corporation": {"瀬戸欣哉"},
    "富士通株式会社 (Fujitsu Limited)": {"山本正已", "鈴木洋史"},
    "Rakuten Group Official": {"國重惇史"},
    "無印良品の家 / MUJI HOUSE": {"堂前宣夫"},
}


def load_celeb_master(master_csv_path: str):
    """
    確定有名人マスタを読み込み、以下を返す:
    - df_master: 抽出された確定有名人DataFrame (699件)
    - celeb_entries: [{'person_name': str, 'patterns': [str, ...], 'person_category': str, 'tier': int}, ...]
    - flat_celeb_list: 重複排除後の全検索パターンリスト (CELEB_LIST)
    """
    df = pd.read_csv(master_csv_path)

    if "corrected_is_celeb_main" in df.columns:
        cond = pd.to_numeric(df["corrected_is_celeb_main"], errors="coerce") == 1
    elif "is_celeb_main" in df.columns:
        cond = pd.to_numeric(df["is_celeb_main"], errors="coerce") == 1
    else:
        raise ValueError("確定有名人リストに corrected_is_celeb_main または is_celeb_main 列がありません。")

    df_master = df[cond].copy().reset_index(drop=True)

    celeb_entries = []
    flat_patterns = []
    seen_patterns = set()

    for _, row in df_master.iterrows():
        p_name = normalize_text(row.get("person_name", ""))
        w_title = normalize_text(row.get("wiki_title", ""))
        # wiki_title に曖昧さ回避括弧 (例: "○○ (俳優)") がある場合は除去
        w_title_clean = re.sub(r"\s*\([^)]*\)$", "", w_title).strip()

        p_cat = normalize_text(row.get("person_category", ""))
        tier_val = int(row.get("corrected_tier", row.get("tier", 0)))

        patterns = []
        for cand in [p_name, w_title_clean]:
            if cand and cand not in patterns:
                patterns.append(cand)
            if cand and cand not in seen_patterns:
                seen_patterns.add(cand)
                flat_patterns.append(cand)

        if p_name:
            celeb_entries.append({
                "person_name": p_name,
                "patterns": patterns,
                "person_category": p_cat,
                "tier": tier_val,
            })

    return df_master, celeb_entries, flat_patterns


def main():
    master_csv = detect_celeb_master_csv()
    video_csv = detect_video_dataset_csv()

    print("=" * 95)
    print("【確定有名人マスタに基づく is_celeb 再判定＆最終マルチレベル分析用データセット作成】")
    print("=" * 95)
    print(f" - 読み込み確定有名人マスタCSV : {master_csv}")
    print(f" - 読み込み動画データセットCSV : {video_csv}")

    # 1. 確定有名人マスタの抽出
    df_master, celeb_entries, flat_celeb_list = load_celeb_master(master_csv)
    tier_counts = df_master["tier"].value_counts().to_dict() if "tier" in df_master.columns else {}
    unit_counts = df_master["analysis_unit"].value_counts().to_dict() if "analysis_unit" in df_master.columns else {}

    print("\n【1. 確定有名人マスタ（CELEB_LIST）抽出結果】")
    print(f" - 確定有名人レコード数 : {len(df_master):,} 件 (Tier 1: {tier_counts.get(1, 0):,} 件, Tier 2: {tier_counts.get(2, 0):,} 件)")
    if unit_counts:
        print(f" - 分析単位別内訳       : 個人={unit_counts.get('個人', 0):,} 件, グループ={unit_counts.get('グループ', 0):,} 件")
    print(f" - 正規化検索パターン数 : {len(flat_celeb_list):,} パターン (person_name + wiki_title 表記ゆれ含む)")
    print(" - 自社経営陣の除外安全弁設定 (当該チャンネル動画のみ除外):")
    for ch_key, exec_set in OWN_CHANNEL_EXEC_EXCLUSIONS.items():
        print(f"    ・{ch_key}: {', '.join(sorted(exec_set))}")

    # 2. 動画データセットの読み込みと is_celeb 再判定
    df = pd.read_csv(video_csv)
    total_raw_rows = len(df)
    total_raw_channels = df["channel_name"].nunique()

    old_celeb_col = pd.to_numeric(df["is_celeb"], errors="coerce").fillna(0).astype(int) if "is_celeb" in df.columns else pd.Series(0, index=df.index)
    old_celeb_count = int((old_celeb_col == 1).sum())
    old_celeb_rate = (old_celeb_count / total_raw_rows * 100.0) if total_raw_rows > 0 else 0.0

    new_is_celeb = []
    matched_names_col = []
    hit_count_col = []
    person_video_counter = Counter()
    excluded_exec_logs = []

    titles = df["title"].fillna("").astype(str).tolist()
    descs = df["description"].fillna("").astype(str).tolist()
    channels = df["channel_name"].fillna("").astype(str).tolist()
    video_ids = df["video_id"].fillna("").astype(str).tolist() if "video_id" in df.columns else [""] * total_raw_rows

    for idx in range(total_raw_rows):
        ch_name = normalize_text(channels[idx])
        combined_text = normalize_text(f"{titles[idx]}\n{descs[idx]}")

        own_exec_exclude = OWN_CHANNEL_EXEC_EXCLUSIONS.get(ch_name, set())

        matched_persons = []
        for entry in celeb_entries:
            p_name = entry["person_name"]
            # いずれかの表記パターンがテキストに含まれるか判定
            if any(pat in combined_text for pat in entry["patterns"]):
                # 自社経営陣の除外ルールチェック
                if entry["person_category"] == "経営者" and p_name in own_exec_exclude:
                    excluded_exec_logs.append((ch_name, video_ids[idx], p_name, titles[idx][:45]))
                    continue
                matched_persons.append(p_name)

        # 1動画内で同一人物を重複カウントしない
        unique_persons = list(dict.fromkeys(matched_persons))
        hit_cnt = len(unique_persons)
        flag = 1 if hit_cnt >= 1 else 0

        new_is_celeb.append(flag)
        matched_names_col.append("|".join(unique_persons))
        hit_count_col.append(hit_cnt)

        for p in unique_persons:
            person_video_counter[p] += 1

    df["is_celeb"] = new_is_celeb
    df["celeb_matched_names"] = matched_names_col
    df["celeb_hit_count"] = hit_count_col

    new_celeb_count = int((df["is_celeb"] == 1).sum())
    new_celeb_rate = (new_celeb_count / total_raw_rows * 100.0) if total_raw_rows > 0 else 0.0

    print("\n【2. 動画単位の is_celeb (0/1) 再判定結果】")
    print(f" - 全動画数 (N) / チャンネル数 : {total_raw_rows:,} 件 / {total_raw_channels} 社")
    print(f" - 更新前 is_celeb == 1        : {old_celeb_count:,} 件 ({old_celeb_rate:.2f}%)")
    print(f" - 更新後 is_celeb == 1        : {new_celeb_count:,} 件 ({new_celeb_rate:.2f}%)")
    print(f" - 差分 (更新後 - 更新前)      : {new_celeb_count - old_celeb_count:+,} 件 ({new_celeb_rate - old_celeb_rate:+.2f} pt)")
    print(f" - 自社経営陣安全弁による除外  : {len(excluded_exec_logs)} 件")
    for ch_n, vid, p_n, t_short in excluded_exec_logs:
        print(f"    ・[除外適用] {ch_n} | video_id={vid} | 経営者={p_n} | {t_short}...")

    # 3. マルチレベル分析用変数の整備とクリーニング
    rename_map = {
        "チャンネル開設月数": "channel_age_months",
        "登録者数（対数）": "log_subscribers",
        "投稿頻度（月毎）": "post_freq_monthly",
        "従業員数（対数）": "log_employees",
        "業界": "industry",
    }
    for jp_col, en_col in rename_map.items():
        if jp_col in df.columns and en_col not in df.columns:
            df[en_col] = df[jp_col]

    # グループ変数
    group_col = "channel_id" if ("channel_id" in df.columns and df["channel_id"].notna().all()) else "channel_name"

    # 目的変数（3指標）：like_rate, comment_rate, log_views
    df["views"] = pd.to_numeric(df["views"], errors="coerce")
    df["likes"] = pd.to_numeric(df["likes"], errors="coerce")
    df["comments"] = pd.to_numeric(df["comments"], errors="coerce")

    if "like_rate" not in df.columns:
        df["like_rate"] = np.where(df["views"] > 0, df["likes"] / df["views"] * 100.0, 0.0)
    else:
        df["like_rate"] = pd.to_numeric(df["like_rate"], errors="coerce")

    if "comment_rate" not in df.columns:
        df["comment_rate"] = np.where(df["views"] > 0, df["comments"] / df["views"] * 100.0, 0.0)
    else:
        df["comment_rate"] = pd.to_numeric(df["comment_rate"], errors="coerce")

    df["log_views"] = np.log1p(np.maximum(df["views"], 0.0))

    # 動画尺（対数）：log_duration
    df["duration_sec"] = pd.to_numeric(df["duration_sec"], errors="coerce")
    df["log_duration"] = np.log1p(np.maximum(df["duration_sec"], 0.0))

    # 動画公開後の経過日数：days_elapsed, log_days_elapsed
    if "days_elapsed" not in df.columns or df["days_elapsed"].isna().all():
        pub_dt = pd.to_datetime(df["published_at"], utc=True, errors="coerce")
        max_pub_dt = pub_dt.max()
        df["days_elapsed"] = (max_pub_dt - pub_dt).dt.total_seconds() / 86400.0
    else:
        df["days_elapsed"] = pd.to_numeric(df["days_elapsed"], errors="coerce")

    df["log_days_elapsed"] = np.log1p(np.maximum(df["days_elapsed"], 0.0))

    # 分析対象変数の数値化と欠損・無限大チェック
    dependent_vars = ["like_rate", "comment_rate", "log_views"]
    level1_base_vars = ["is_series", "is_staff", "is_celeb", "has_timestamp", "log_duration"]
    control_vars = ["log_days_elapsed"]
    level2_vars = ["log_subscribers", "channel_age_months", "post_freq_monthly"]

    for col in dependent_vars + level1_base_vars + control_vars + level2_vars:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    check_cols = [group_col, "channel_name"] + dependent_vars + level1_base_vars + control_vars + level2_vars
    df = df.replace([np.inf, -np.inf], np.nan)
    df_clean = df.dropna(subset=check_cols).copy().reset_index(drop=True)

    clean_rows = len(df_clean)
    dropped_rows = total_raw_rows - clean_rows
    clean_channels = df_clean[group_col].nunique()

    # 動画レベル Within中心化変数（全31社データ上で各動画の値からチャンネル平均値を引いた値・5項目）
    level1_within_vars = []
    for col in level1_base_vars:
        w_col = f"{col}_within"
        df_clean[w_col] = df_clean[col] - df_clean.groupby(group_col)[col].transform("mean")
        level1_within_vars.append(w_col)

    print("\n【3. マルチレベル分析用変数の整備とクリーニング結果】")
    print(f" - クリーニング前総行数 : {total_raw_rows:,} 行 ({total_raw_channels} 社)")
    print(f" - 欠損・無限大除外行数 : {dropped_rows:,} 行")
    print(f" - 最終確定行数 (N)     : {clean_rows:,} 行 ({clean_channels} 社)")
    print(" - 整備済み変数一覧:")
    print(f"    ・グループ変数           : {group_col} (および channel_name)")
    print(f"    ・目的変数 (3指標)       : {', '.join(dependent_vars)}")
    print(f"    ・動画レベル統制変数     : {', '.join(control_vars)}")
    print(f"    ・チャンネルレベル変数   : {', '.join(level2_vars)}")
    print(f"    ・動画レベル生変数(5項目): {', '.join(level1_base_vars)}")
    print(f"    ・Within中心化変数(5項目): {', '.join(level1_within_vars)}")

    # 4. CSV保存 (dataset_celeb_final_clean.csv)
    output_csv = "dataset_celeb_final_clean.csv"
    df_clean.to_csv(output_csv, index=False, encoding="utf_8_sig")
    print(f"\n -> 保存完了: {output_csv} (文字コード: utf_8_sig, {clean_rows:,} 行 × {len(df_clean.columns)} 列)")

    # 5. チャンネル別の動画数および is_celeb == 1 件数・割合の一覧表
    print("\n" + "=" * 95)
    print("【4. チャンネル別 (全31社) の動画数および is_celeb == 1 件数・割合一覧表】")
    print("=" * 95)
    ch_summary = (
        df_clean.groupby(["channel_id", "channel_name"], as_index=False)
        .agg(
            video_count=("video_id", "count"),
            celeb_count=("is_celeb", "sum"),
            celeb_rate=("is_celeb", lambda s: s.mean() * 100.0),
        )
        .sort_values(by=["celeb_count", "video_count"], ascending=[False, False])
        .reset_index(drop=True)
    )
    print(f"{'No':>2} | {'チャンネル名':<42} | {'動画数':>7} | {'is_celeb=1':>10} | {'割合(%)':>8}")
    print("-" * 85)
    for i, r in ch_summary.iterrows():
        print(
            f"{i+1:>2} | {str(r['channel_name']):<42} | {int(r['video_count']):>7,d} | "
            f"{int(r['celeb_count']):>10,d} | {float(r['celeb_rate']):>7.2f}%"
        )
    print("-" * 85)
    print(
        f"{'計':>2} | {'全31チャンネル合計':<42} | {clean_rows:>7,d} | "
        f"{int(df_clean['is_celeb'].sum()):>10,d} | {float(df_clean['is_celeb'].mean()*100.0):>7.2f}%"
    )

    # 6. ヒット件数上位の有名人トップ20
    print("\n" + "=" * 95)
    print("【5. ヒット動画件数上位の有名人トップ20（誤判定が混ざっていないかの最終確認）】")
    print("=" * 95)
    master_info_map = {}
    for _, r in df_master.iterrows():
        pn = normalize_text(r["person_name"])
        master_info_map[pn] = (
            int(r.get("corrected_tier", r.get("tier", 0))),
            str(r.get("person_category", "")),
            str(r.get("entity_type", "")),
            str(r.get("wiki_title", "")),
        )

    print(f"{'順位':>4} | {'有名人名 (person_name)':<20} | {'ヒット動画数':>10} | {'Tier':>4} | {'カテゴリ':<10} | {'Wikipedia記事名'}")
    print("-" * 90)
    for rank, (p_name, cnt) in enumerate(person_video_counter.most_common(20), start=1):
        t_val, cat_val, et_val, wt_val = master_info_map.get(p_name, (0, "", "", ""))
        print(f"{rank:>4} | {p_name:<20} | {cnt:>10,d} | Tier{t_val} | {cat_val:<10} | {wt_val}")
    print("=" * 95)


if __name__ == "__main__":
    main()
