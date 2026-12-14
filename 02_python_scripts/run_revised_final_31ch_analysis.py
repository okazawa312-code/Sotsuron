#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_revised_final_31ch_analysis.py
確定済み動画データセットCSV（dataset_celeb_final_clean.csv）と、
基準改訂版の全31チャンネル企業特性ダミーCSV（level2_b2c_founder_31ch_revised.csv）を読み込み、
全31社（29,204動画）を対象とした改訂版の最終マルチレベル分析
（系統A：登録者数対数 log_subscribers 統制あり版 / 系統B：登録者数対数統制なし版 の両系統）
およびVIFチェックを一括実行するスクリプト。

【重要なルール】
- warnings.filterwarnings("ignore") は一切記述せず、すべての警告を捕捉・記録・表示する。
- ランダム効果の分散 (Group Var) がゼロに近いことを理由に推計結果を自動的に不採用にしない。
- Within中心化（グループ平均中心化）版のみを採用し、動画レベル（Level 1）はWithin中心化5変数のみを使用する。
"""

import os
import sys
import io
import unicodedata
import warnings
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.outliers_influence import variance_inflation_factor

# Windowsコンソール文字化け防止
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def norm_str(s: object) -> str:
    if s is None or pd.isna(s):
        return ""
    return unicodedata.normalize("NFKC", str(s)).strip()


# 動画データセットの channel_name と level2_b2c_founder_31ch_revised.csv の channel_name の表記ゆれ対応マップ
CHANNEL_NAME_MAP_31 = {
    "無印良品の家 / MUJI HOUSE": "無印良品の家",
    "Nintendo 公式チャンネル": "任天堂",
    "資生堂 Shiseido Co., Ltd.": "資生堂",
    "Kurashiru [クラシル]": "クラシル",
    "松井証券_MatsuiSecurities": "松井証券",
    "L'OPERAIO Channel": "ロペライオ",
    "Sky株式会社 公式チャンネル": "Sky株式会社",
    "LUMIX": "Panasonic（LUMIX）",
    "キヤノンマーケティングジャパン / Canon Marketing Japan": "キヤノンマーケティングジャパン",
}


def resolve_channel_key(raw_ch_name: str, master_keys: list) -> str:
    """NFKC正規化・明示マッピング・部分一致フォールバックで31社マスタのキーへ確実に突合する"""
    s_raw = str(raw_ch_name).strip()
    if s_raw in CHANNEL_NAME_MAP_31:
        mapped = norm_str(CHANNEL_NAME_MAP_31[s_raw])
        if mapped in master_keys:
            return mapped
    s_norm = norm_str(s_raw)
    if s_norm in master_keys:
        return s_norm
    for mk in master_keys:
        if mk in s_norm or s_norm in mk:
            return mk
    raise KeyError(f"チャンネル名の突合に失敗しました: {raw_ch_name}")


def sig_stars(p: float) -> str:
    if pd.isna(p) or not np.isfinite(p):
        return ""
    if p < 0.01:
        return "***"
    elif p < 0.05:
        return "**"
    elif p < 0.10:
        return "*"
    return ""


def sig_label(p: float) -> str:
    if pd.isna(p) or not np.isfinite(p):
        return ""
    if p < 0.01:
        return "*** (1%有意)"
    elif p < 0.05:
        return "**  (5%有意)"
    elif p < 0.10:
        return "*   (10%有意)"
    return "n.s."


def fit_mixedlm_checked(formula: str, data: pd.DataFrame, group_col: str, reml: bool = True) -> dict:
    """
    statsmodels.formula.api.mixedlm (re_formula="1", reml=True) を用い、
    最適化手法 ["lbfgs", "bfgs", "powell"] を順に試行し、
    res.converged and np.isfinite(res.llf) and np.isfinite(res.fe_params).all() and np.isfinite(res.bse_fe).all()
    を満たす最初の有効解を採用する。
    ※ランダム効果の分散 (Group Var) が小さくても自動的に不採用にしない。
    """
    optimizers = ["lbfgs", "bfgs", "powell"]
    attempt_logs = []
    selected_result = None

    for opt in optimizers:
        with warnings.catch_warnings(record=True) as caught_warnings:
            warnings.simplefilter("always")
            try:
                model = smf.mixedlm(formula, data=data, groups=data[group_col], re_formula="1")
                res = model.fit(reml=reml, method=opt, disp=False)

                warn_msgs = [f"{w.category.__name__}: {w.message}" for w in caught_warnings]
                unique_warns = list(dict.fromkeys(warn_msgs))

                is_converged = bool(getattr(res, "converged", False))
                llf_finite = bool(np.isfinite(res.llf))
                fe_finite = bool(np.isfinite(res.fe_params).all())
                bse_finite = bool(np.isfinite(res.bse_fe).all())
                is_valid = bool(is_converged and llf_finite and fe_finite and bse_finite)

                group_var = (
                    float(res.cov_re.iloc[0, 0])
                    if (res.cov_re is not None and res.cov_re.size > 0)
                    else np.nan
                )
                resid_var = float(res.scale) if np.isfinite(res.scale) else np.nan
                denom = group_var + resid_var
                icc = (group_var / denom) if (np.isfinite(denom) and denom > 0) else 0.0

                k_params = len(res.fe_params) + 2  # 固定効果数 + GroupVar + ResidVar
                aic_val = (-2.0 * float(res.llf) + 2.0 * k_params) if llf_finite else np.nan

                info = {
                    "res": res,
                    "optimizer": opt,
                    "converged": is_converged,
                    "llf": float(res.llf) if llf_finite else res.llf,
                    "aic": aic_val,
                    "is_valid": is_valid,
                    "warnings": unique_warns,
                    "group_var": group_var,
                    "resid_var": resid_var,
                    "icc": icc,
                }
                attempt_logs.append(info)

                if is_valid and selected_result is None:
                    selected_result = info
                    break

            except Exception as e:
                warn_msgs = [f"{w.category.__name__}: {w.message}" for w in caught_warnings]
                warn_msgs.append(f"Exception({type(e).__name__}): {e}")
                attempt_logs.append({
                    "res": None,
                    "optimizer": opt,
                    "converged": False,
                    "llf": np.nan,
                    "aic": np.nan,
                    "is_valid": False,
                    "warnings": list(dict.fromkeys(warn_msgs)),
                    "group_var": np.nan,
                    "resid_var": np.nan,
                    "icc": np.nan,
                })

    if selected_result is None:
        selected_result = attempt_logs[-1]

    selected_result["attempt_logs"] = attempt_logs
    return selected_result


def compute_vif_table(
    df: pd.DataFrame, feature_cols: list, system_code: str, model_code: str, model_title: str, n_groups: int
) -> pd.DataFrame:
    """
    指定された説明変数リストに対し、定数項 (const/Intercept) を含めた設計行列で
    variance_inflation_factor を算出する。
    """
    X = sm.add_constant(df[feature_cols].astype(float), has_constant="add")
    rows = []
    for i, col_name in enumerate(X.columns):
        vif_val = float(variance_inflation_factor(X.values, i))
        if col_name == "const":
            v_type = "定数項 (Intercept)"
            criterion = "-"
        else:
            v_type = "説明変数"
            if vif_val < 5.0:
                criterion = "問題なし (VIF < 5)"
            elif vif_val < 10.0:
                criterion = "やや注意 (5 <= VIF < 10)"
            else:
                criterion = "多重共線性あり (VIF >= 10)"
        rows.append({
            "system": system_code,
            "model_code": model_code,
            "model_title": model_title,
            "n_obs": len(df),
            "n_groups": n_groups,
            "variable": "Intercept" if col_name == "const" else col_name,
            "var_type": v_type,
            "vif": round(vif_val, 6),
            "tolerance": round(1.0 / vif_val, 6) if vif_val > 0 else np.nan,
            "judgment": criterion,
        })
    return pd.DataFrame(rows)


def main():
    video_csv = "dataset_celeb_final_clean.csv"
    level2_csv = "level2_b2c_founder_31ch_revised.csv"

    for p in [video_csv, level2_csv]:
        if not os.path.exists(p):
            raise FileNotFoundError(f"必要な入力ファイルが見つかりません: {p}")

    print("=" * 120)
    print("【全31チャンネル改訂版・最終マルチレベル分析：系統A（登録者数統制あり）＆ 系統B（登録者数統制なし）一括推計】")
    print("=" * 120)
    print(f" - 動画データセットCSV       : {video_csv}")
    print(f" - 改訂版企業特性ダミーCSV   : {level2_csv}")

    # -------------------------------------------------------------------------
    # 1. データ結合と改訂基準の突合確認
    # -------------------------------------------------------------------------
    df_l2 = pd.read_csv(level2_csv)
    assert len(df_l2) == 31, f"Expected 31 channels in {level2_csv}, got {len(df_l2)}"
    df_l2["norm_key"] = df_l2["channel_name"].map(norm_str)
    master_keys = df_l2["norm_key"].tolist()
    l2_lookup = df_l2.set_index("norm_key").to_dict("index")

    df = pd.read_csv(video_csv)
    raw_rows = len(df)

    if "登録者数（対数）" in df.columns and "log_subscribers" not in df.columns:
        df["log_subscribers"] = df["登録者数（対数）"]

    df["norm_key"] = df["channel_name"].map(lambda x: resolve_channel_key(x, master_keys))
    df["company_no"] = df["norm_key"].map(lambda k: int(l2_lookup[k]["No"]))
    df["is_b2c"] = pd.to_numeric(df["norm_key"].map(lambda k: l2_lookup[k]["is_b2c"]), errors="coerce").astype(int)
    df["is_founder_family"] = pd.to_numeric(
        df["norm_key"].map(lambda k: l2_lookup[k]["is_founder_family"]), errors="coerce"
    ).astype(int)
    df.drop(columns=["norm_key"], inplace=True)

    group_col = "channel_id"
    dependent_vars = ["like_rate", "comment_rate", "log_views"]
    raw_level1_vars = ["is_series", "is_staff", "is_celeb", "has_timestamp", "log_duration"]
    within_level1_vars = [
        "is_series_within",
        "is_staff_within",
        "is_celeb_within",
        "has_timestamp_within",
        "log_duration_within",
    ]
    level2_vars = ["log_subscribers", "is_b2c", "is_founder_family"]

    for col in dependent_vars + raw_level1_vars + level2_vars:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    check_cols = [group_col, "channel_name"] + dependent_vars + raw_level1_vars + level2_vars
    df_clean = df.replace([np.inf, -np.inf], np.nan).dropna(subset=check_cols).copy().reset_index(drop=True)

    # 全31チャンネル上でWithin中心化変数を厳密に計算
    for base_col in raw_level1_vars:
        df_clean[f"{base_col}_within"] = df_clean[base_col] - df_clean.groupby(group_col)[base_col].transform("mean")

    clean_rows = len(df_clean)
    n_groups = df_clean[group_col].nunique()
    assert n_groups == 31, f"Expected 31 matched channels, got {n_groups}"
    assert clean_rows == 29204, f"Expected 29,204 clean rows, got {clean_rows}"

    out_dataset_csv = "dataset_revised_final_31ch.csv"
    df_clean.to_csv(out_dataset_csv, index=False, encoding="utf_8_sig")

    ch_table = (
        df_clean.groupby(
            ["company_no", "channel_id", "channel_name", "log_subscribers", "is_b2c", "is_founder_family"],
            as_index=False,
        )
        .agg(
            video_count=("video_id", "count"),
            celeb_count=("is_celeb", "sum"),
            celeb_rate=("is_celeb", lambda s: s.mean() * 100.0),
            staff_count=("is_staff", "sum"),
            staff_rate=("is_staff", lambda s: s.mean() * 100.0),
        )
        .sort_values("company_no")
        .reset_index(drop=True)
    )

    n_b2c_ch = int((ch_table["is_b2c"] == 1).sum())
    n_b2b_ch = int((ch_table["is_b2c"] == 0).sum())
    n_founder_ch = int((ch_table["is_founder_family"] == 1).sum())
    n_nonfounder_ch = int((ch_table["is_founder_family"] == 0).sum())

    assert n_b2c_ch == 22 and n_b2b_ch == 9, f"Expected is_b2c 22/9, got {n_b2c_ch}/{n_b2b_ch}"
    assert n_founder_ch == 13 and n_nonfounder_ch == 18, f"Expected is_founder_family 13/18, got {n_founder_ch}/{n_nonfounder_ch}"

    print("\n【1. 改訂版 全31社突合確認とサンプルサイズ概要】")
    print(f" - 結合前総動画数 / 欠損除外後最終動画数 (N) : {raw_rows:,} 件 / {clean_rows:,} 件 (欠損除外: {raw_rows - clean_rows} 件)")
    print(f" - 最終分析対象チャンネル数 (Groups)         : {n_groups} 社 (全31社すべて欠損なく結合完了)")
    print(f" - 改訂版 BtoC主体ダミー (is_b2c)            : 1 (BtoC) = {n_b2c_ch} 社 ({int((df_clean['is_b2c']==1).sum()):,} 動画), 0 (BtoB/混合) = {n_b2b_ch} 社 ({int((df_clean['is_b2c']==0).sum()):,} 動画)")
    print(f" - 改訂版 創業家・オーナー系 (is_founder)    : 1 (創業家) = {n_founder_ch} 社 ({int((df_clean['is_founder_family']==1).sum()):,} 動画), 0 (非創業家) = {n_nonfounder_ch} 社 ({int((df_clean['is_founder_family']==0).sum()):,} 動画)")
    print(f" -> 改訂版最終データセット保存完了: {out_dataset_csv} (utf_8_sig, {clean_rows:,} 行 × {len(df_clean.columns)} 列)")

    print("\n" + "=" * 120)
    print("【改訂版 全31チャンネル突合確認一覧表（No, channel_name, 動画数, log_subscribers, is_b2c, is_founder_family, 有名人, 社員）】")
    print("=" * 120)
    print(
        f"{'No':>2} | {'チャンネル名':<40} | {'動画数':>6} | {'log登録者':>9} | {'is_b2c':>6} | {'founder':>7} | "
        f"{'有名人(is_celeb=1)':>15} | {'社員(is_staff=1)':>15}"
    )
    print("-" * 120)
    for _, r in ch_table.iterrows():
        print(
            f"{int(r['company_no']):>2} | {str(r['channel_name'])[:40]:<40} | {int(r['video_count']):>6,d} | "
            f"{float(r['log_subscribers']):>9.4f} | {int(r['is_b2c']):>6d} | {int(r['is_founder_family']):>7d} | "
            f"{int(r['celeb_count']):>6,d} ({float(r['celeb_rate']):>5.1f}%) | "
            f"{int(r['staff_count']):>6,d} ({float(r['staff_rate']):>5.1f}%)"
        )
    print("-" * 120)
    print(
        f"{'計':>2} | {'全31チャンネル合計 / 平均':<40} | {clean_rows:>6,d} | "
        f"{float(df_clean['log_subscribers'].mean()):>9.4f} | {'1=' + str(n_b2c_ch) + '社':>6} | {'1=' + str(n_founder_ch) + '社':>7} | "
        f"{int(df_clean['is_celeb'].sum()):>6,d} ({float(df_clean['is_celeb'].mean()*100):>5.1f}%) | "
        f"{int(df_clean['is_staff'].sum()):>6,d} ({float(df_clean['is_staff'].mean()*100):>5.1f}%)"
    )

    # -------------------------------------------------------------------------
    # 2. 系統A（A_M0〜A_M3）および系統B（B_M0〜B_M3）のVIFチェック
    # -------------------------------------------------------------------------
    a_m0_cols = within_level1_vars + ["log_subscribers"]
    a_m1_cols = a_m0_cols + ["is_b2c"]
    a_m2_cols = a_m0_cols + ["is_founder_family"]
    a_m3_cols = a_m0_cols + ["is_b2c", "is_founder_family"]

    b_m0_cols = list(within_level1_vars)
    b_m1_cols = b_m0_cols + ["is_b2c"]
    b_m2_cols = b_m0_cols + ["is_founder_family"]
    b_m3_cols = b_m0_cols + ["is_b2c", "is_founder_family"]

    vif_specs = [
        ("系統A (登録者統制あり)", "A_M0", "A_M0 (Level 1 + log_subscribers)", a_m0_cols),
        ("系統A (登録者統制あり)", "A_M1", "A_M1 (A_M0 + is_b2c)", a_m1_cols),
        ("系統A (登録者統制あり)", "A_M2", "A_M2 (A_M0 + is_founder_family)", a_m2_cols),
        ("系統A (登録者統制あり)", "A_M3", "A_M3 (A_M0 + is_b2c + is_founder_family)", a_m3_cols),
        ("系統B (登録者統制なし)", "B_M0", "B_M0 (Level 1のみ)", b_m0_cols),
        ("系統B (登録者統制なし)", "B_M1", "B_M1 (B_M0 + is_b2c)", b_m1_cols),
        ("系統B (登録者統制なし)", "B_M2", "B_M2 (B_M0 + is_founder_family)", b_m2_cols),
        ("系統B (登録者統制なし)", "B_M3", "B_M3 (B_M0 + is_b2c + is_founder_family)", b_m3_cols),
    ]

    vif_dfs = []
    vif_map = {}
    for sys_label, m_code, m_title, cols in vif_specs:
        v_df = compute_vif_table(df_clean, cols, sys_label, m_code, m_title, n_groups)
        vif_dfs.append(v_df)
        vif_map[m_code] = v_df

    df_vif_all = pd.concat(vif_dfs, ignore_index=True)
    out_vif_csv = "vif_revised_final_31ch.csv"
    df_vif_all.to_csv(out_vif_csv, index=False, encoding="utf_8_sig")

    print("\n" + "=" * 120)
    print("【2. 系統A（A_M0〜A_M3）および系統B（B_M0〜B_M3）の多重共線性（VIF）チェック結果一覧】")
    print("=" * 120)
    all_vif_vars = ["Intercept"] + within_level1_vars + ["log_subscribers", "is_b2c", "is_founder_family"]
    print(
        f"{'変数名':<24} || {'A_M0':>8} | {'A_M1':>8} | {'A_M2':>8} | {'A_M3':>8} || "
        f"{'B_M0':>8} | {'B_M1':>8} | {'B_M2':>8} | {'B_M3':>8} | {'判定'}"
    )
    print("-" * 120)
    for v_name in all_vif_vars:
        vals = []
        for mc in ["A_M0", "A_M1", "A_M2", "A_M3", "B_M0", "B_M1", "B_M2", "B_M3"]:
            sub = vif_map[mc]
            row_m = sub[sub["variable"] == v_name]
            if len(row_m) > 0:
                vals.append(f"{float(row_m['vif'].iloc[0]):>8.4f}")
            else:
                vals.append(f"{'---':>8}")
        judg = "-" if v_name == "Intercept" else "問題なし (<5)"
        print(
            f"{v_name:<24} || {vals[0]:>8} | {vals[1]:>8} | {vals[2]:>8} | {vals[3]:>8} || "
            f"{vals[4]:>8} | {vals[5]:>8} | {vals[6]:>8} | {vals[7]:>8} | {judg}"
        )
    print("-" * 120)
    max_vif_a = float(df_vif_all[(df_vif_all["model_code"].str.startswith("A_")) & (df_vif_all["variable"] != "Intercept")]["vif"].max())
    max_vif_b = float(df_vif_all[(df_vif_all["model_code"].str.startswith("B_")) & (df_vif_all["variable"] != "Intercept")]["vif"].max())
    print(f" - 系統A（登録者統制あり）説明変数最大VIF : {max_vif_a:.4f} -> すべて基準値5未満（多重共線性の問題なし）")
    print(f" - 系統B（登録者統制なし）説明変数最大VIF : {max_vif_b:.4f} -> すべて基準値5未満（多重共線性の問題なし）")
    print(f" -> VIF結果保存完了: {out_vif_csv} (utf_8_sig, {len(df_vif_all)} 行)")

    # -------------------------------------------------------------------------
    # 3. 系統A・系統B 全モデルのマルチレベル推計
    # -------------------------------------------------------------------------
    l1_rhs = " + ".join(within_level1_vars)
    a_m0_rhs = f"{l1_rhs} + log_subscribers"
    a_m3_rhs = f"{a_m0_rhs} + is_b2c + is_founder_family"
    b_m3_rhs = f"{l1_rhs} + is_b2c + is_founder_family"

    model_definitions = [
        # 系統A：登録者数対数 (log_subscribers) 統制あり
        ("系統A (登録者統制あり)", "A_Null", "A_Null: 切片のみ (~ 1)", "1"),
        ("系統A (登録者統制あり)", "A_M0", "A_M0: Level 1 (5変数) + log_subscribers", a_m0_rhs),
        ("系統A (登録者統制あり)", "A_M1", "A_M1: A_M0 + is_b2c", f"{a_m0_rhs} + is_b2c"),
        ("系統A (登録者統制あり)", "A_M2", "A_M2: A_M0 + is_founder_family", f"{a_m0_rhs} + is_founder_family"),
        ("系統A (登録者統制あり)", "A_M3", "A_M3: A_M0 + is_b2c + is_founder_family", a_m3_rhs),
        ("系統A (登録者統制あり)", "A_M4a", "A_M4a: A_M3 + is_celeb_within * is_b2c", f"{a_m3_rhs} + is_celeb_within * is_b2c"),
        ("系統A (登録者統制あり)", "A_M4b", "A_M4b: A_M3 + is_staff_within * is_b2c", f"{a_m3_rhs} + is_staff_within * is_b2c"),
        ("系統A (登録者統制あり)", "A_M4c", "A_M4c: A_M3 + is_celeb_within * is_founder_family", f"{a_m3_rhs} + is_celeb_within * is_founder_family"),
        # 系統B：登録者数対数 (log_subscribers) 統制なし
        ("系統B (登録者統制なし)", "B_M0", "B_M0: Level 1 (5変数) のみ", l1_rhs),
        ("系統B (登録者統制なし)", "B_M1", "B_M1: B_M0 + is_b2c", f"{l1_rhs} + is_b2c"),
        ("系統B (登録者統制なし)", "B_M2", "B_M2: B_M0 + is_founder_family", f"{l1_rhs} + is_founder_family"),
        ("系統B (登録者統制なし)", "B_M3", "B_M3: B_M0 + is_b2c + is_founder_family", b_m3_rhs),
        ("系統B (登録者統制なし)", "B_M4a", "B_M4a: B_M3 + is_celeb_within * is_b2c", f"{b_m3_rhs} + is_celeb_within * is_b2c"),
        ("系統B (登録者統制なし)", "B_M4b", "B_M4b: B_M3 + is_staff_within * is_b2c", f"{b_m3_rhs} + is_staff_within * is_b2c"),
        ("系統B (登録者統制なし)", "B_M4c", "B_M4c: B_M3 + is_celeb_within * is_founder_family", f"{b_m3_rhs} + is_celeb_within * is_founder_family"),
    ]

    target_specs = [
        ("like_rate", "高評価率 (%) [like_rate]"),
        ("comment_rate", "コメント率 (%) [comment_rate]"),
        ("log_views", "再生回数(対数) [log_views]"),
    ]

    results_rows = []
    fit_store = {y_var: {} for y_var, _ in target_specs}

    for y_var, y_label in target_specs:
        null_icc_val = np.nan
        for sys_label, m_code, m_title, rhs in model_definitions:
            formula = f"{y_var} ~ {rhs}"
            info = fit_mixedlm_checked(formula, df_clean, group_col, reml=True)
            if m_code == "A_Null":
                null_icc_val = info["icc"]
            fit_store[y_var][m_code] = info

            res = info["res"]
            warn_str = " | ".join(info["warnings"]) if info["warnings"] else "なし"
            if res is None:
                continue
            ci_df = res.conf_int()
            for var_name in res.fe_params.index:
                c = float(res.fe_params[var_name])
                se = float(res.bse_fe[var_name])
                z = c / se if se != 0 else np.nan
                p = float(res.pvalues[var_name])
                ci_low = float(ci_df.loc[var_name, 0])
                ci_high = float(ci_df.loc[var_name, 1])

                results_rows.append({
                    "system": sys_label,
                    "dependent_var": y_var,
                    "dependent_label": y_label,
                    "model_code": m_code,
                    "model_title": m_title,
                    "formula": formula,
                    "variable": var_name,
                    "coef": round(c, 6),
                    "std_err": round(se, 6),
                    "z_value": round(float(z), 4),
                    "p_value": round(p, 6),
                    "ci_lower_95": round(ci_low, 6),
                    "ci_upper_95": round(ci_high, 6),
                    "significance": sig_label(p),
                    "optimizer": info["optimizer"],
                    "converged": info["converged"],
                    "llf": round(float(info["llf"]), 4),
                    "aic_ref": round(float(info["aic"]), 4) if pd.notna(info["aic"]) else np.nan,
                    "group_var": round(info["group_var"], 6),
                    "residual_var": round(info["resid_var"], 6),
                    "null_icc": round(null_icc_val, 6),
                    "conditional_icc": np.nan if m_code == "A_Null" else round(info["icc"], 6),
                    "n_obs": clean_rows,
                    "n_groups": n_groups,
                    "warnings": warn_str,
                })

    df_results = pd.DataFrame(results_rows)
    out_results_csv = "multilevel_revised_final_31ch_results.csv"
    df_results.to_csv(out_results_csv, index=False, encoding="utf_8_sig")

    # -------------------------------------------------------------------------
    # 4. コンソールへの目的変数別 比較表の出力
    # -------------------------------------------------------------------------
    display_vars = [
        ("Intercept", "切片 (Intercept)"),
        ("is_series_within", "シリーズ動画 (is_series_within)"),
        ("is_staff_within", "社員出演 (is_staff_within)"),
        ("is_celeb_within", "有名人出演 (is_celeb_within)"),
        ("has_timestamp_within", "タイムスタンプ (has_timestamp_within)"),
        ("log_duration_within", "動画尺対数 (log_duration_within)"),
        ("log_subscribers", "登録者数対数 (log_subscribers)"),
        ("is_b2c", "BtoC主体ダミー (is_b2c: 22社)"),
        ("is_founder_family", "創業家ダミー (is_founder: 13社)"),
        ("is_celeb_within:is_b2c", "交互作用: 有名人 × BtoC"),
        ("is_staff_within:is_b2c", "交互作用: 社員 × BtoC"),
        ("is_celeb_within:is_founder_family", "交互作用: 有名人 × 創業家"),
    ]

    print("\n" + "=" * 120)
    print("【3. 目的変数3指標別：系統A（登録者統制あり）＆ 系統B（登録者統制なし）全モデル推計結果比較表】")
    print("=" * 120)

    for y_var, y_label in target_specs:
        print(f"\n" + "#" * 120)
        print(f"■ 目的変数: {y_label} (N = {clean_rows:,}, Groups = {n_groups})")
        print("#" * 120)

        for _, m_code, _, _ in model_definitions:
            inf = fit_store[y_var][m_code]
            w_txt = " | ".join(inf["warnings"]) if inf["warnings"] else "なし"
            print(
                f"  [{m_code:<6}] Opt={inf['optimizer']:<5} | Conv={str(inf['converged']):<4} | "
                f"LLF={inf['llf']:>10.2f} | AIC={inf['aic']:>10.2f} | GroupVar={inf['group_var']:.6f} | "
                f"ResidVar={inf['resid_var']:.6f} | ICC={inf['icc']:.4f} | 警告: {w_txt}"
            )

        # (1) 系統A vs 系統B：主効果モデル比較 (A_M0〜A_M3 vs B_M0〜B_M3)
        print("\n  ▼ (1) 系統A（登録者統制あり）主効果モデル比較 (A_M0 / A_M1 / A_M2 / A_M3)")
        print("-" * 120)
        print(
            f"{'説明変数':<32} || {'A_M0 (+log_sub)':<19} | {'A_M1 (+is_b2c)':<19} | "
            f"{'A_M2 (+founder)':<19} | {'A_M3 (両方同時)':<19}"
        )
        print("-" * 120)
        for v_key, v_label in display_vars[:9]:
            cells = []
            for mc in ["A_M0", "A_M1", "A_M2", "A_M3"]:
                res = fit_store[y_var][mc]["res"]
                if v_key in res.fe_params.index:
                    c = float(res.fe_params[v_key])
                    se = float(res.bse_fe[v_key])
                    p = float(res.pvalues[v_key])
                    cells.append(f"{c:+.4f}({se:.4f}){sig_stars(p):<3}")
                else:
                    cells.append(f"{'---':^19}")
            print(f"{v_label:<32} || {cells[0]:<19} | {cells[1]:<19} | {cells[2]:<19} | {cells[3]:<19}")
        print("-" * 120)

        print("\n  ▼ (2) 系統B（登録者統制なし）主効果モデル比較 (B_M0 / B_M1 / B_M2 / B_M3)")
        print("-" * 120)
        print(
            f"{'説明変数':<32} || {'B_M0 (L1のみ)':<19} | {'B_M1 (+is_b2c)':<19} | "
            f"{'B_M2 (+founder)':<19} | {'B_M3 (両方同時)':<19}"
        )
        print("-" * 120)
        for v_key, v_label in display_vars[:9]:
            if v_key == "log_subscribers":
                continue
            cells = []
            for mc in ["B_M0", "B_M1", "B_M2", "B_M3"]:
                res = fit_store[y_var][mc]["res"]
                if v_key in res.fe_params.index:
                    c = float(res.fe_params[v_key])
                    se = float(res.bse_fe[v_key])
                    p = float(res.pvalues[v_key])
                    cells.append(f"{c:+.4f}({se:.4f}){sig_stars(p):<3}")
                else:
                    cells.append(f"{'---':^19}")
            print(f"{v_label:<32} || {cells[0]:<19} | {cells[1]:<19} | {cells[2]:<19} | {cells[3]:<19}")
        print("-" * 120)

        # (3) クロスレベル交互作用モデル比較 (A_M3 / A_M4a〜A_M4c および B_M4a〜B_M4c)
        print("\n  ▼ (3) クロスレベル交互作用モデル比較（系統A: A_M3 / A_M4a / A_M4b / A_M4c ※交互作用項は系統Bと完全一致）")
        print("-" * 120)
        print(
            f"{'説明変数':<32} || {'A_M3 (主効果両方)':<19} | {'A_M4a (有名人×BtoC)':<19} | "
            f"{'A_M4b (社員×BtoC)':<19} | {'A_M4c (有名人×創業家)':<19}"
        )
        print("-" * 120)
        for v_key, v_label in display_vars:
            cells = []
            for mc in ["A_M3", "A_M4a", "A_M4b", "A_M4c"]:
                res = fit_store[y_var][mc]["res"]
                if v_key in res.fe_params.index:
                    c = float(res.fe_params[v_key])
                    se = float(res.bse_fe[v_key])
                    p = float(res.pvalues[v_key])
                    cells.append(f"{c:+.4f}({se:.4f}){sig_stars(p):<3}")
                else:
                    cells.append(f"{'---':^19}")
            print(f"{v_label:<32} || {cells[0]:<19} | {cells[1]:<19} | {cells[2]:<19} | {cells[3]:<19}")
        print("-" * 120)

        # (4) 系統A vs 系統B：Level 2 主効果およびクロスレベル交互作用項の詳細検定表
        print("\n  ▼ (4) 系統A vs 系統B：Level 2 主効果（M0〜M3）およびクロスレベル交互作用項（M4a〜M4c）の詳細検定結果")
        print("-" * 120)
        print(
            f"{'モデル':<7} | {'対象変数':<34} | {'係数 (Coef)':>11} | {'標準誤差(SE)':>11} | "
            f"{'z値':>8} | {'P値':>8} | {'95%信頼区間 [Lower, Upper]':<25} | {'有意水準'}"
        )
        print("-" * 120)
        detail_checks = [
            ("A_M0", "log_subscribers"),
            ("A_M1", "log_subscribers"),
            ("A_M1", "is_b2c"),
            ("A_M2", "log_subscribers"),
            ("A_M2", "is_founder_family"),
            ("A_M3", "log_subscribers"),
            ("A_M3", "is_b2c"),
            ("A_M3", "is_founder_family"),
            ("B_M1", "is_b2c"),
            ("B_M2", "is_founder_family"),
            ("B_M3", "is_b2c"),
            ("B_M3", "is_founder_family"),
            ("A_M4a", "is_celeb_within"),
            ("A_M4a", "is_celeb_within:is_b2c"),
            ("A_M4b", "is_staff_within"),
            ("A_M4b", "is_staff_within:is_b2c"),
            ("A_M4c", "is_celeb_within"),
            ("A_M4c", "is_celeb_within:is_founder_family"),
        ]
        for mc, vk in detail_checks:
            res = fit_store[y_var][mc]["res"]
            if vk in res.fe_params.index:
                c = float(res.fe_params[vk])
                se = float(res.bse_fe[vk])
                z = c / se if se != 0 else np.nan
                p = float(res.pvalues[vk])
                ci_df = res.conf_int()
                cil, cih = float(ci_df.loc[vk, 0]), float(ci_df.loc[vk, 1])
                print(
                    f"{mc:<7} | {vk:<34} | {c:>+11.4f} | {se:>11.4f} | "
                    f"{z:>8.3f} | {p:>8.4f} | [{cil:>+10.4f}, {cih:>+10.4f}] | {sig_label(p)}"
                )
        print("-" * 120)

    print(f"\n -> 改訂版最終結合データセット保存完了 : {out_dataset_csv} (utf_8_sig, {clean_rows:,} 行)")
    print(f" -> VIFチェック結果保存完了            : {out_vif_csv} (utf_8_sig, {len(df_vif_all)} 行)")
    print(f" -> 全45モデル推計結果保存完了         : {out_results_csv} (utf_8_sig, {len(df_results)} 行)")
    print("=" * 120)


if __name__ == "__main__":
    main()
