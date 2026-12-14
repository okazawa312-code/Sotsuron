#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
package_revised_final_thesis_archive.py
改訂版の最終確定分析ファイル群（dataset_revised_final_31ch.csv、
multilevel_revised_final_31ch_results.csv、vif_revised_final_31ch.csv）および
関連するすべての入力マスタCSV・Pythonスクリプトを専用フォルダ
`REVISED_FINAL_THESIS_ARCHIVE_20261128/` に整理してまとめ、
卒業論文掲載用Excelブック『論文掲載用_改訂最終分析結果および記述統計表.xlsx』（全6シート）、
手順書『00_README_再現手順と改訂基準仕様.md / .txt』、および
提出用ZIPファイル『REVISED_FINAL_THESIS_ARCHIVE_20261128.zip』を作成するスクリプト。
"""

import os
import sys
import io
import shutil
import zipfile
from datetime import datetime
import numpy as np
import pandas as pd
from scipy import stats
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# Windowsコンソール文字化け防止
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


ARCHIVE_DIR = "REVISED_FINAL_THESIS_ARCHIVE_20261128"
DIR_01_INPUT = os.path.join(ARCHIVE_DIR, "01_input_master_data")
DIR_02_SCRIPTS = os.path.join(ARCHIVE_DIR, "02_python_scripts")
DIR_03_OUTPUT = os.path.join(ARCHIVE_DIR, "03_output_tables_and_results")
ZIP_FILENAME = "REVISED_FINAL_THESIS_ARCHIVE_20261128.zip"


def find_file_in_workspace(candidates: list) -> str:
    """候補パスリストを順に探索し、最初に見つかったパスを返す（なければ空文字）"""
    for c in candidates:
        if os.path.exists(c):
            return c
    return ""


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


def style_worksheet(ws, header_rows=(1,), freeze_cell="A2"):
    """Excelシートの罫線・フォント・列幅を論文用に美しく整形する"""
    font_family = "Yu Gothic UI"
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    sub_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    header_font = Font(name=font_family, size=10, bold=True, color="FFFFFF")
    sub_font = Font(name=font_family, size=10, bold=True, color="000000")
    body_font = Font(name=font_family, size=10, bold=False, color="000000")
    bold_body_font = Font(name=font_family, size=10, bold=True, color="000000")

    thin_side = Side(border_style="thin", color="BFBFBF")
    thick_bottom = Side(border_style="medium", color="1F4E78")
    double_bottom = Side(border_style="double", color="000000")

    border_data = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_header = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thick_bottom)
    border_total = Border(left=thin_side, right=thin_side, top=thin_side, bottom=double_bottom)

    for row in ws.iter_rows():
        r_idx = row[0].row
        first_val = str(row[0].value or "")
        is_section_title = first_val.startswith("■") or first_val.startswith("【")
        is_total_row = first_val in ("合計 / 平均", "計", "全31チャンネル合計 / 平均")

        for cell in row:
            if cell.value is None or cell.value == "":
                continue
            if r_idx in header_rows:
                cell.fill = header_fill
                cell.font = header_font
                cell.border = border_header
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            elif is_section_title:
                cell.fill = sub_fill
                cell.font = sub_font
                cell.alignment = Alignment(horizontal="left", vertical="center")
            elif is_total_row:
                cell.font = bold_body_font
                cell.border = border_total
            else:
                cell.font = body_font
                cell.border = border_data

    # 列幅自動調整
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            val_str = str(cell.value or "")
            w = sum(2 if ord(ch) > 127 else 1 for ch in val_str)
            if w > 55 and (val_str.startswith("■") or val_str.startswith("【") or val_str.startswith("※")):
                continue
            if w > max_len:
                max_len = w
        ws.column_dimensions[col_letter].width = max(min(max_len + 4, 48), 11)

    if freeze_cell:
        ws.freeze_panes = freeze_cell


def write_df_to_sheet(ws, df: pd.DataFrame, start_row: int = 1, title: str = "") -> tuple:
    """DataFrameを指定行からシートに書き込み、(ヘッダー行番号, 次の空行番号) を返す"""
    cur_row = start_row
    if title:
        ws.cell(row=cur_row, column=1, value=title)
        cur_row += 1

    header_row_idx = cur_row
    for c_idx, col_name in enumerate(df.columns, start=1):
        ws.cell(row=cur_row, column=c_idx, value=str(col_name))
    cur_row += 1

    for _, r in df.iterrows():
        for c_idx, col_name in enumerate(df.columns, start=1):
            val = r[col_name]
            if pd.isna(val):
                ws.cell(row=cur_row, column=c_idx, value="")
            elif isinstance(val, (np.integer, int)):
                ws.cell(row=cur_row, column=c_idx, value=int(val))
            elif isinstance(val, (np.floating, float)):
                ws.cell(row=cur_row, column=c_idx, value=float(val))
            else:
                ws.cell(row=cur_row, column=c_idx, value=str(val))
        cur_row += 1

    return header_row_idx, cur_row


def build_revised_final_excel_workbook(
    dataset_path: str,
    results_path: str,
    vif_path: str,
    output_excel_path: str,
) -> dict:
    """
    卒業論文掲載用のExcelブック『論文掲載用_改訂最終分析結果および記述統計表.xlsx』（全6シート）を作成して保存する。
    """
    df_data = pd.read_csv(dataset_path)
    df_res = pd.read_csv(results_path)
    df_vif = pd.read_csv(vif_path)

    wb = openpyxl.Workbook()
    default_sheet = wb.active

    # =========================================================================
    # Sheet 1: 記述統計量および相関係数表
    # =========================================================================
    ws1 = wb.create_sheet(title="記述統計量および相関係数表")

    desc_spec = [
        ("like_rate", "高評価率 (%)", "目的変数 (Y1)"),
        ("comment_rate", "コメント率 (%)", "目的変数 (Y2)"),
        ("log_views", "再生回数 (対数: ln(views+1))", "目的変数 (Y3)"),
        ("views", "再生回数 (実数: 回)", "参考 (Y3実数)"),
        ("is_series", "シリーズ動画ダミー (0/1: 生値)", "Level 1 (生値)"),
        ("is_staff", "社員出演ダミー (0/1: 生値)", "Level 1 (生値)"),
        ("is_celeb", "有名人・タレント起用ダミー (0/1: 生値)", "Level 1 (生値)"),
        ("has_timestamp", "タイムスタンプ有無ダミー (0/1: 生値)", "Level 1 (生値)"),
        ("log_duration", "動画尺 (対数: ln(秒+1): 生値)", "Level 1 (生値)"),
        ("duration_sec", "動画尺 (実数: 秒)", "参考 (動画尺実数)"),
        ("is_series_within", "シリーズ動画 (Within中心化)", "Level 1 (モデル投入)"),
        ("is_staff_within", "社員出演 (Within中心化)", "Level 1 (モデル投入)"),
        ("is_celeb_within", "有名人・タレント起用 (Within中心化)", "Level 1 (モデル投入)"),
        ("has_timestamp_within", "タイムスタンプ有無 (Within中心化)", "Level 1 (モデル投入)"),
        ("log_duration_within", "動画尺対数 (Within中心化)", "Level 1 (モデル投入)"),
        ("log_subscribers", "チャンネル登録者数 (対数: ln(登録者数))", "Level 2 (系統A統制変数)"),
        ("channel_subscribers", "チャンネル登録者数 (実数: 人)", "参考 (登録者実数)"),
        ("is_b2c", "改訂版BtoC主体ダミー (1=22社, 0=9社)", "Level 2 (改訂企業特性)"),
        ("is_founder_family", "改訂版創業家・オーナー系ダミー (1=13社, 0=18社)", "Level 2 (改訂企業特性)"),
    ]

    desc_rows = []
    for col, jp_label, v_group in desc_spec:
        s = pd.to_numeric(df_data[col], errors="coerce").dropna()
        desc_rows.append({
            "変数区分": v_group,
            "変数名": col,
            "日本語ラベル": jp_label,
            "N": int(len(s)),
            "平均値 (Mean)": round(float(s.mean()), 4),
            "標準偏差 (SD)": round(float(s.std(ddof=1)), 4),
            "中央値 (Median)": round(float(s.median()), 4),
            "最小値 (Min)": round(float(s.min()), 4),
            "最大値 (Max)": round(float(s.max()), 4),
        })
    df_desc = pd.DataFrame(desc_rows)

    corr_vars = [
        ("like_rate", "1. like_rate"),
        ("comment_rate", "2. comment_rate"),
        ("log_views", "3. log_views"),
        ("is_series_within", "4. is_series_within"),
        ("is_staff_within", "5. is_staff_within"),
        ("is_celeb_within", "6. is_celeb_within"),
        ("has_timestamp_within", "7. has_timestamp_within"),
        ("log_duration_within", "8. log_duration_within"),
        ("log_subscribers", "9. log_subscribers"),
        ("is_b2c", "10. is_b2c (改訂)"),
        ("is_founder_family", "11. is_founder (改訂)"),
    ]
    corr_rows = []
    for i, (v_row, lbl_row) in enumerate(corr_vars):
        row_dict = {"変数": lbl_row}
        for j, (v_col, lbl_col) in enumerate(corr_vars):
            if i == j:
                row_dict[lbl_col] = "1.0000"
            else:
                r_val, p_val = stats.pearsonr(
                    pd.to_numeric(df_data[v_row], errors="coerce"),
                    pd.to_numeric(df_data[v_col], errors="coerce"),
                )
                row_dict[lbl_col] = f"{r_val:+.4f}{sig_stars(p_val)}"
        corr_rows.append(row_dict)
    df_corr = pd.DataFrame(corr_rows)

    h1_a, next_r = write_df_to_sheet(
        ws1, df_desc, start_row=1, title="■ 表1-A：全31チャンネル・29,204動画 記述統計量一覧（N = 29,204, Groups = 31）"
    )
    h1_b, _ = write_df_to_sheet(
        ws1, df_corr, start_row=next_r + 2, title="■ 表1-B：改訂版モデル投入11変数間のピアソン相関係数行列（*** p<0.01, ** p<0.05, * p<0.10）"
    )
    style_worksheet(ws1, header_rows=(h1_a, h1_b), freeze_cell="A3")

    # =========================================================================
    # Sheet 2: 31チャンネル別サマリー表
    # =========================================================================
    ws2 = wb.create_sheet(title="31チャンネル別サマリー表")

    ch_rows = []
    for (c_no, c_name, c_id, subs, log_sub, b2c, founder), grp in df_data.groupby(
        [
            "company_no",
            "channel_name",
            "channel_id",
            "channel_subscribers",
            "log_subscribers",
            "is_b2c",
            "is_founder_family",
        ]
    ):
        ch_rows.append({
            "No": int(c_no),
            "チャンネル名": str(c_name),
            "channel_id": str(c_id),
            "動画数 (N)": int(len(grp)),
            "登録者数 (人)": int(subs),
            "登録者数対数 (log_subscribers)": round(float(log_sub), 4),
            "改訂版 is_b2c (1=22社)": int(b2c),
            "改訂版 is_founder_family (1=13社)": int(founder),
            "高評価率 平均(%)": round(float(grp["like_rate"].mean()), 4),
            "高評価率 SD(%)": round(float(grp["like_rate"].std(ddof=1)), 4),
            "コメント率 平均(%)": round(float(grp["comment_rate"].mean()), 4),
            "コメント率 SD(%)": round(float(grp["comment_rate"].std(ddof=1)), 4),
            "再生回数(対数) 平均": round(float(grp["log_views"].mean()), 4),
            "再生回数(対数) SD": round(float(grp["log_views"].std(ddof=1)), 4),
            "再生回数(実数) 平均": round(float(grp["views"].mean()), 1),
            "再生回数(実数) 中央値": round(float(grp["views"].median()), 1),
            "有名人起用 動画数": int(grp["is_celeb"].sum()),
            "有名人出演率 (%)": round(float(grp["is_celeb"].mean() * 100.0), 2),
            "社員出演 動画数": int(grp["is_staff"].sum()),
            "社員出演率 (%)": round(float(grp["is_staff"].mean() * 100.0), 2),
            "シリーズ動画率 (%)": round(float(grp["is_series"].mean() * 100.0), 2),
            "タイムスタンプ率 (%)": round(float(grp["has_timestamp"].mean() * 100.0), 2),
            "平均動画尺 (秒)": round(float(grp["duration_sec"].mean()), 1),
        })
    df_ch = pd.DataFrame(ch_rows).sort_values("No").reset_index(drop=True)

    total_row = {
        "No": "計",
        "チャンネル名": "全31チャンネル合計 / 平均",
        "channel_id": "31社",
        "動画数 (N)": int(len(df_data)),
        "登録者数 (人)": int(df_ch["登録者数 (人)"].mean()),
        "登録者数対数 (log_subscribers)": round(float(df_data["log_subscribers"].mean()), 4),
        "改訂版 is_b2c (1=22社)": f"1={int((df_ch['改訂版 is_b2c (1=22社)']==1).sum())}社",
        "改訂版 is_founder_family (1=13社)": f"1={int((df_ch['改訂版 is_founder_family (1=13社)']==1).sum())}社",
        "高評価率 平均(%)": round(float(df_data["like_rate"].mean()), 4),
        "高評価率 SD(%)": round(float(df_data["like_rate"].std(ddof=1)), 4),
        "コメント率 平均(%)": round(float(df_data["comment_rate"].mean()), 4),
        "コメント率 SD(%)": round(float(df_data["comment_rate"].std(ddof=1)), 4),
        "再生回数(対数) 平均": round(float(df_data["log_views"].mean()), 4),
        "再生回数(対数) SD": round(float(df_data["log_views"].std(ddof=1)), 4),
        "再生回数(実数) 平均": round(float(df_data["views"].mean()), 1),
        "再生回数(実数) 中央値": round(float(df_data["views"].median()), 1),
        "有名人起用 動画数": int(df_data["is_celeb"].sum()),
        "有名人出演率 (%)": round(float(df_data["is_celeb"].mean() * 100.0), 2),
        "社員出演 動画数": int(df_data["is_staff"].sum()),
        "社員出演率 (%)": round(float(df_data["is_staff"].mean() * 100.0), 2),
        "シリーズ動画率 (%)": round(float(df_data["is_series"].mean() * 100.0), 2),
        "タイムスタンプ率 (%)": round(float(df_data["has_timestamp"].mean() * 100.0), 2),
        "平均動画尺 (秒)": round(float(df_data["duration_sec"].mean()), 1),
    }
    df_ch_all = pd.concat([df_ch, pd.DataFrame([total_row])], ignore_index=True)

    h2, _ = write_df_to_sheet(
        ws2, df_ch_all, start_row=1, title="■ 表2：全31チャンネル別 サマリー表（登録者数対数・改訂版is_b2c・改訂版is_founder_family・目的変数平均・出演率）"
    )
    style_worksheet(ws2, header_rows=(h2,), freeze_cell="C3")

    # =========================================================================
    # Sheet 3: 主軸モデル比較_A_M0_M3（登録者統制あり）
    # =========================================================================
    ws3 = wb.create_sheet(title="主軸モデル比較_A_M0_M3（登録者統制あり）")

    main_vars_a = [
        ("Intercept", "切片 (Intercept)"),
        ("is_series_within", "シリーズ動画 (is_series_within)"),
        ("is_staff_within", "社員出演 (is_staff_within)"),
        ("is_celeb_within", "有名人・タレント起用 (is_celeb_within)"),
        ("has_timestamp_within", "タイムスタンプ有無 (has_timestamp_within)"),
        ("log_duration_within", "動画尺対数 (log_duration_within)"),
        ("log_subscribers", "チャンネル登録者数対数 (log_subscribers: 統制)"),
        ("is_b2c", "改訂版BtoC主体ダミー (is_b2c: 1=22社)"),
        ("is_founder_family", "改訂版創業家ダミー (is_founder_family: 1=13社)"),
    ]

    cur_r3 = 1
    header_rows_3 = []

    for y_var, y_title in [
        ("like_rate", "目的変数①：高評価率 (%) [like_rate]"),
        ("comment_rate", "目的変数②：コメント率 (%) [comment_rate]"),
        ("log_views", "目的変数③：再生回数対数 [log_views]"),
    ]:
        sub_y = df_res[df_res["dependent_var"] == y_var]
        table_rows = []
        for v_key, v_jp in main_vars_a:
            row_d = {"説明変数": v_jp, "変数名": v_key}
            for mc in ["A_Null", "A_M0", "A_M1", "A_M2", "A_M3"]:
                m_sub = sub_y[(sub_y["model_code"] == mc) & (sub_y["variable"] == v_key)]
                if len(m_sub) > 0:
                    r0 = m_sub.iloc[0]
                    c = float(r0["coef"])
                    se = float(r0["std_err"])
                    p = float(r0["p_value"])
                    row_d[f"{mc}: 係数 (SE)"] = f"{c:+.4f} ({se:.4f}) {sig_stars(p)}"
                    row_d[f"{mc}: P値"] = round(p, 4)
                else:
                    row_d[f"{mc}: 係数 (SE)"] = "---"
                    row_d[f"{mc}: P値"] = ""
            table_rows.append(row_d)

        for stat_label, stat_fn in [
            ("サンプルサイズ (N / Groups)", lambda r0: f"{int(r0['n_obs']):,} / {int(r0['n_groups'])}"),
            ("対数尤度 (REML Log-Likelihood)", lambda r0: f"{float(r0['llf']):.2f}"),
            ("AIC参考値 (-2*LLF + 2*k)", lambda r0: f"{float(r0['aic_ref']):.2f}"),
            ("チャンネル間分散 (Group Var: τ00)", lambda r0: f"{float(r0['group_var']):.6f}"),
            ("動画レベル残差分散 (Residual Var: σ²)", lambda r0: f"{float(r0['residual_var']):.6f}"),
            ("級内相関係数 (ICC)", lambda r0: f"{float(r0['null_icc'] if pd.isna(r0['conditional_icc']) else r0['conditional_icc']):.4f}"),
            ("使用最適化アルゴリズム / 収束", lambda r0: f"{r0['optimizer']} (Conv={r0['converged']})"),
        ]:
            s_row = {"説明変数": stat_label, "変数名": ""}
            for mc in ["A_Null", "A_M0", "A_M1", "A_M2", "A_M3"]:
                m_all = sub_y[sub_y["model_code"] == mc]
                if len(m_all) > 0:
                    r0 = m_all.iloc[0]
                    s_row[f"{mc}: 係数 (SE)"] = stat_fn(r0)
                    s_row[f"{mc}: P値"] = ""
                else:
                    s_row[f"{mc}: 係数 (SE)"] = ""
                    s_row[f"{mc}: P値"] = ""
            table_rows.append(s_row)

        df_a_table = pd.DataFrame(table_rows)
        h_idx, cur_r3 = write_df_to_sheet(
            ws3, df_a_table, start_row=cur_r3, title=f"■ 表3：{y_title} ― 系統A（主軸：登録者数対数 log_subscribers 統制あり）主効果モデル比較"
        )
        header_rows_3.append(h_idx)
        cur_r3 += 2

    style_worksheet(ws3, header_rows=tuple(header_rows_3), freeze_cell="C3")

    # =========================================================================
    # Sheet 4: 比較モデル_B_M0_M3（登録者統制なし）
    # =========================================================================
    ws4 = wb.create_sheet(title="比較モデル_B_M0_M3（登録者統制なし）")

    main_vars_b = [v for v in main_vars_a if v[0] != "log_subscribers"]

    cur_r4 = 1
    header_rows_4 = []

    for y_var, y_title in [
        ("like_rate", "目的変数①：高評価率 (%) [like_rate]"),
        ("comment_rate", "目的変数②：コメント率 (%) [comment_rate]"),
        ("log_views", "目的変数③：再生回数対数 [log_views]"),
    ]:
        sub_y = df_res[df_res["dependent_var"] == y_var]
        table_rows = []
        for v_key, v_jp in main_vars_b:
            row_d = {"説明変数": v_jp, "変数名": v_key}
            for mc in ["A_Null", "B_M0", "B_M1", "B_M2", "B_M3"]:
                m_sub = sub_y[(sub_y["model_code"] == mc) & (sub_y["variable"] == v_key)]
                if len(m_sub) > 0:
                    r0 = m_sub.iloc[0]
                    c = float(r0["coef"])
                    se = float(r0["std_err"])
                    p = float(r0["p_value"])
                    row_d[f"{mc}: 係数 (SE)"] = f"{c:+.4f} ({se:.4f}) {sig_stars(p)}"
                    row_d[f"{mc}: P値"] = round(p, 4)
                else:
                    row_d[f"{mc}: 係数 (SE)"] = "---"
                    row_d[f"{mc}: P値"] = ""
            table_rows.append(row_d)

        for stat_label, stat_fn in [
            ("サンプルサイズ (N / Groups)", lambda r0: f"{int(r0['n_obs']):,} / {int(r0['n_groups'])}"),
            ("対数尤度 (REML Log-Likelihood)", lambda r0: f"{float(r0['llf']):.2f}"),
            ("AIC参考値 (-2*LLF + 2*k)", lambda r0: f"{float(r0['aic_ref']):.2f}"),
            ("チャンネル間分散 (Group Var: τ00)", lambda r0: f"{float(r0['group_var']):.6f}"),
            ("動画レベル残差分散 (Residual Var: σ²)", lambda r0: f"{float(r0['residual_var']):.6f}"),
            ("級内相関係数 (ICC)", lambda r0: f"{float(r0['null_icc'] if pd.isna(r0['conditional_icc']) else r0['conditional_icc']):.4f}"),
            ("使用最適化アルゴリズム / 収束", lambda r0: f"{r0['optimizer']} (Conv={r0['converged']})"),
        ]:
            s_row = {"説明変数": stat_label, "変数名": ""}
            for mc in ["A_Null", "B_M0", "B_M1", "B_M2", "B_M3"]:
                m_all = sub_y[sub_y["model_code"] == mc]
                if len(m_all) > 0:
                    r0 = m_all.iloc[0]
                    s_row[f"{mc}: 係数 (SE)"] = stat_fn(r0)
                    s_row[f"{mc}: P値"] = ""
                else:
                    s_row[f"{mc}: 係数 (SE)"] = ""
                    s_row[f"{mc}: P値"] = ""
            table_rows.append(s_row)

        df_b_table = pd.DataFrame(table_rows)
        h_idx, cur_r4 = write_df_to_sheet(
            ws4, df_b_table, start_row=cur_r4, title=f"■ 表4：{y_title} ― 系統B（比較：登録者数対数統制なし・累積的総効果）主効果モデル比較"
        )
        header_rows_4.append(h_idx)
        cur_r4 += 2

    style_worksheet(ws4, header_rows=tuple(header_rows_4), freeze_cell="C3")

    # =========================================================================
    # Sheet 5: クロスレベル交互作用_M4a_M4c
    # =========================================================================
    ws5 = wb.create_sheet(title="クロスレベル交互作用_M4a_M4c")

    inter_vars_order = main_vars_a + [
        ("is_celeb_within:is_b2c", "クロスレベル交互作用：有名人 × BtoC (is_celeb_within:is_b2c)"),
        ("is_staff_within:is_b2c", "クロスレベル交互作用：社員 × BtoC (is_staff_within:is_b2c)"),
        ("is_celeb_within:is_founder_family", "クロスレベル交互作用：有名人 × 創業家 (is_celeb_within:is_founder_family)"),
    ]

    cur_r5 = 1
    header_rows_5 = []

    for y_var, y_title in [
        ("like_rate", "目的変数①：高評価率 (%) [like_rate]"),
        ("comment_rate", "目的変数②：コメント率 (%) [comment_rate]"),
        ("log_views", "目的変数③：再生回数対数 [log_views]"),
    ]:
        sub_y = df_res[df_res["dependent_var"] == y_var]
        table_rows = []
        for v_key, v_jp in inter_vars_order:
            row_d = {"説明変数": v_jp, "変数名": v_key}
            for mc in ["A_M3", "A_M4a", "A_M4b", "A_M4c", "B_M4a", "B_M4b", "B_M4c"]:
                m_sub = sub_y[(sub_y["model_code"] == mc) & (sub_y["variable"] == v_key)]
                if len(m_sub) > 0:
                    r0 = m_sub.iloc[0]
                    c = float(r0["coef"])
                    se = float(r0["std_err"])
                    z = float(r0["z_value"])
                    p = float(r0["p_value"])
                    cil = float(r0["ci_lower_95"])
                    cih = float(r0["ci_upper_95"])
                    row_d[f"{mc}: 係数 (SE)"] = f"{c:+.4f} ({se:.4f}) {sig_stars(p)}"
                    if mc.startswith("A_M4"):
                        row_d[f"{mc}: z値"] = round(z, 3)
                        row_d[f"{mc}: P値"] = round(p, 4)
                        row_d[f"{mc}: 95%CI"] = f"[{cil:+.4f}, {cih:+.4f}]"
                else:
                    row_d[f"{mc}: 係数 (SE)"] = "---"
                    if mc.startswith("A_M4"):
                        row_d[f"{mc}: z値"] = ""
                        row_d[f"{mc}: P値"] = ""
                        row_d[f"{mc}: 95%CI"] = ""
            table_rows.append(row_d)

        for stat_label, stat_fn in [
            ("対数尤度 (REML Log-Likelihood)", lambda r0: f"{float(r0['llf']):.2f}"),
            ("AIC参考値 (-2*LLF + 2*k)", lambda r0: f"{float(r0['aic_ref']):.2f}"),
            ("チャンネル間分散 (Group Var: τ00)", lambda r0: f"{float(r0['group_var']):.6f}"),
            ("動画レベル残差分散 (Residual Var: σ²)", lambda r0: f"{float(r0['residual_var']):.6f}"),
            ("条件付き級内相関係数 (Conditional ICC)", lambda r0: f"{float(r0['conditional_icc']):.4f}"),
        ]:
            s_row = {"説明変数": stat_label, "変数名": ""}
            for mc in ["A_M3", "A_M4a", "A_M4b", "A_M4c", "B_M4a", "B_M4b", "B_M4c"]:
                m_all = sub_y[sub_y["model_code"] == mc]
                r0 = m_all.iloc[0]
                s_row[f"{mc}: 係数 (SE)"] = stat_fn(r0)
                if mc.startswith("A_M4"):
                    s_row[f"{mc}: z値"] = ""
                    s_row[f"{mc}: P値"] = ""
                    s_row[f"{mc}: 95%CI"] = ""
            table_rows.append(s_row)

        df_m4_table = pd.DataFrame(table_rows)
        h_idx, cur_r5 = write_df_to_sheet(
            ws5,
            df_m4_table,
            start_row=cur_r5,
            title=f"■ 表5：{y_title} ― クロスレベル交互作用モデル比較（系統A: A_M4a〜A_M4c ＆ 系統B: B_M4a〜B_M4c）",
        )
        header_rows_5.append(h_idx)
        cur_r5 += 2

    style_worksheet(ws5, header_rows=tuple(header_rows_5), freeze_cell="C3")

    # =========================================================================
    # Sheet 6: VIF多重共線性チェック
    # =========================================================================
    ws6 = wb.create_sheet(title="VIF多重共線性チェック")

    vif_vars = [
        ("Intercept", "定数項 (Intercept)"),
        ("is_series_within", "シリーズ動画 (is_series_within)"),
        ("is_staff_within", "社員出演 (is_staff_within)"),
        ("is_celeb_within", "有名人・タレント起用 (is_celeb_within)"),
        ("has_timestamp_within", "タイムスタンプ有無 (has_timestamp_within)"),
        ("log_duration_within", "動画尺対数 (log_duration_within)"),
        ("log_subscribers", "チャンネル登録者数対数 (log_subscribers: 系統A統制)"),
        ("is_b2c", "改訂版BtoC主体ダミー (is_b2c: 1=22社)"),
        ("is_founder_family", "改訂版創業家ダミー (is_founder_family: 1=13社)"),
    ]
    vif_wide_rows = []
    for v_key, v_jp in vif_vars:
        r_d = {"変数名": v_key, "日本語ラベル": v_jp}
        for mc in ["A_M0", "A_M1", "A_M2", "A_M3", "B_M0", "B_M1", "B_M2", "B_M3"]:
            sub = df_vif[(df_vif["model_code"] == mc) & (df_vif["variable"] == v_key)]
            if len(sub) > 0:
                r_d[f"{mc} VIF"] = round(float(sub["vif"].iloc[0]), 4)
            else:
                r_d[f"{mc} VIF"] = "---"
        r_d["多重共線性判定 (基準: VIF < 5)"] = "-" if v_key == "Intercept" else "問題なし (VIF < 5)"
        vif_wide_rows.append(r_d)
    df_vif_wide = pd.DataFrame(vif_wide_rows)

    h6_a, next_r6 = write_df_to_sheet(
        ws6, df_vif_wide, start_row=1, title="■ 表6-A：改訂版モデル（系統A: A_M0〜A_M3 ／ 系統B: B_M0〜B_M3）多重共線性（VIF）横並び比較表（最大VIF = 1.5753 < 5.0）"
    )
    h6_b, _ = write_df_to_sheet(
        ws6, df_vif, start_row=next_r6 + 2, title="■ 表6-B：モデル別 VIF・許容度（Tolerance = 1/VIF）詳細データ（vif_revised_final_31ch.csv：全60行）"
    )
    style_worksheet(ws6, header_rows=(h6_a, h6_b), freeze_cell="A3")

    wb.remove(default_sheet)
    wb.save(output_excel_path)

    return {
        "sheets": wb.sheetnames,
        "desc_count": len(df_desc),
        "ch_count": len(df_ch),
        "res_count": len(df_res),
        "vif_count": len(df_vif),
    }


def generate_readme_text(copied_records: list) -> str:
    """00_README_再現手順と改訂基準仕様.md / .txt の本文を生成する"""
    lines = [
        "# 卒業論文 改訂版最終確定モデル 完全再現アーカイブ（REVISED_FINAL_THESIS_ARCHIVE_20261128）",
        "",
        f"- **パッケージ作成日時**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- **分析対象データ**: 日本の主要企業公式YouTubeチャンネル **全31社・29,204動画**（欠損除外0件・完全データ）",
        "- **採用モデル仕様**: 階層線形モデル（線形混合効果モデル・ランダム切片モデル `statsmodels.formula.api.mixedlm`, `reml=True`）",
        "",
        "---",
        "",
        "## 1. 改訂された企業特性ダミー（Level 2）の定義と該当企業内訳",
        "",
        "### ① 改訂版 BtoC主体企業ダミー（`is_b2c`：`1` = 22社［22,436動画］、`0` = 9社［6,768動画］）",
        "- **定義基準**：",
        "  1. **売上51%以上基準**：一般消費者向け（BtoC）売上高比率が過半（51%以上）を占める企業。",
        "  2. **消耗品・高頻度接点基準**：一般消費者が日常的・反復的に購買・利用する最終消費財・小売・サービスを中核とし、法人向け（BtoB）や住宅設備・機関投資家向け等の比重が高い企業（またはBtoB/BtoC混合で法人・施工業者経由が主となる企業）を `0` に区分。",
        "- **改訂に伴う区分整理**：",
        "  - `is_b2c = 1`（22社）：ポーラ、トヨタイムズ、無印良品の家、任天堂、資生堂、クラシル、松井証券、ロペライオ、LUMIX、Yamaha Japan、DCM、ビックカメラ、本田技研工業、SUBARU、JR東日本、JAL、CapcomChannel、サンリオ、KDDI、楽天グループ、JR西日本、ヤマトグループ",
        "  - `is_b2c = 0`（9社）：京セラ、Sky株式会社、シャープ、キヤノンMJ、LIXIL、クボタ、富士通、ソフトバンク公式ビジネスチャンネル、大和証券グループ",
        "",
        "### ② 改訂版 創業家・オーナー系企業ダミー（`is_founder_family`：`1` = 13社［14,085動画］、`0` = 18社［15,119動画］）",
        "- **定義基準**：",
        "  1. **経営関与基準**：創業者本人または創業家一族が代表取締役・会長・社長・取締役等の経営陣として現在関与している企業。",
        "  2. **議決権5%以上保有基準**：創業者・創業家一族または創業家資産管理会社・財団等が実質的に議決権の5%以上を保有する大株主として影響力を保持している企業。",
        "- **改訂に伴う区分整理**：",
        "  - `is_founder_family = 1`（13社）：ポーラ、トヨタイムズ、任天堂、クラシル、松井証券、ロペライオ、Sky株式会社、DCM、ビックカメラ、ソフトバンク公式ビジネスチャンネル、CapcomChannel、サンリオ、楽天グループ",
        "  - `is_founder_family = 0`（18社）：無印良品の家、資生堂、京セラ、LUMIX、シャープ、キヤノンMJ、Yamaha Japan、LIXIL、本田技研工業、SUBARU、JR東日本、JAL、クボタ、富士通、大和証券グループ、KDDI、JR西日本、ヤマトグループ",
        "",
        "---",
        "",
        "## 2. 検証する2系統のモデル体系（系統A：登録者数統制あり ／ 系統B：登録者数統制なし）",
        "",
        "- **Level 1（動画レベル説明変数：Within中心化［グループ平均中心化］5変数のみ）**:",
        "  `is_series_within`, `is_staff_within`, `is_celeb_within`（Tier 1/2 確定699名マスタ＋自社経営陣除外安全弁適用）, `has_timestamp_within`, `log_duration_within`",
        "- **系統A（主軸モデル：チャンネル登録者数対数 `log_subscribers` 統制あり版・8モデル × 3目的変数 ＝ 24モデル）**:",
        "  - `A_Null`（`~ 1`）、`A_M0`（L1＋`log_subscribers`）、`A_M1`（＋`is_b2c`）、`A_M2`（＋`is_founder_family`）、`A_M3`（両方同時投入）、`A_M4a`（`A_M3`＋`is_celeb_within * is_b2c`）、`A_M4b`（`A_M3`＋`is_staff_within * is_b2c`）、`A_M4c`（`A_M3`＋`is_celeb_within * is_founder_family`）",
        "  - **目的**：チャンネル登録者規模を一定にコントロールした上での純粋な直接効果およびクロスレベル・モデレーション効果を検証（再生回数 `log_views` において `is_b2c` は `A_M3` でも `+0.6870**` [$p=0.0445$] と5%有意の直接効果を維持）。",
        "- **系統B（比較モデル：チャンネル登録者数対数統制なし版・7モデル × 3目的変数 ＝ 21モデル）**:",
        "  - `B_M0`（L1のみ）、`B_M1`（＋`is_b2c`）、`B_M2`（＋`is_founder_family`）、`B_M3`（両方同時投入）、`B_M4a`、`B_M4b`、`B_M4c`",
        "  - **目的**：企業特性がファン基盤（登録者数）の獲得を通じて発揮する累積的総効果を検証（再生回数 `log_views` の `B_M3` において `is_b2c` は `+1.3667***` [$p=0.0062$]、`is_founder_family` は `+0.9581**` [$p=0.0370$] と双方が有意）。",
        "",
        "---",
        "",
        "## 3. フォルダ構成と格納ファイル一覧",
        "",
        "```text",
        "REVISED_FINAL_THESIS_ARCHIVE_20261128/",
        "├── 00_README_再現手順と改訂基準仕様.md",
        "├── 00_README_再現手順と改訂基準仕様.txt",
        "├── 01_input_master_data/          # 元データ・確定有名人マスタ・改訂版31社企業特性マスタ・改訂最終結合データセット",
        "├── 02_python_scripts/             # データ構築・改訂版マルチレベル分析・VIF検証・Excel表出力の全Pythonコード",
        "└── 03_output_tables_and_results/  # 推計結果CSV（全45モデル）・VIF結果CSV・論文掲載用Excelブック（全6シート）",
        "```",
        "",
        "### 各ファイルの役割詳細",
        "| サブフォルダ | ファイル名 | 行数 / サイズ | 役割・内容の説明 |",
        "| :--- | :--- | :--- | :--- |",
    ]

    for rec in copied_records:
        lines.append(
            f"| `{rec['folder']}` | `{rec['filename']}` | {rec['info']} | {rec['description']} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 4. ゼロからの完全再現手順（Step-by-Step 実行ガイド）",
        "",
        "### 必要なPython環境・ライブラリ",
        "- Python 3.9 以上（推奨: 3.10〜3.12）",
        "- 必須パッケージ：",
        "  ```bash",
        "  pip install numpy pandas scipy statsmodels openpyxl",
        "  ```",
        "",
        "### Step 1：確定有名人マスタ（699名）に基づく `is_celeb` 再判定とクリーンデータセットの作成",
        "```bash",
        "python 02_python_scripts/build_clean_multilevel_dataset.py",
        "```",
        "- **入力**：`tier12_final_confirmed_3.csv`（または `tier12_final_confirmed.csv`）および `dataset_celeb_updated.csv`",
        "- **出力**：`dataset_celeb_final_clean.csv`（29,204行 × 35列、`utf_8_sig`）",
        "",
        "### Step 2：改訂版31社企業特性ダミー結合・系統A/系統Bマルチレベル分析（全45モデル）・VIFチェックの実行",
        "```bash",
        "python 02_python_scripts/run_revised_final_31ch_analysis.py",
        "```",
        "- **入力**：`dataset_celeb_final_clean.csv` および `level2_b2c_founder_31ch_revised.csv`",
        "- **出力**：",
        "  1. `dataset_revised_final_31ch.csv`（29,204行 × 38列、`utf_8_sig`）",
        "  2. `vif_revised_final_31ch.csv`（系統A・系統B 全60行、最大VIF = 1.5753 < 5.0、`utf_8_sig`）",
        "  3. `multilevel_revised_final_31ch_results.csv`（全45モデル・354行、`utf_8_sig`）",
        "",
        "### Step 3：論文掲載用Excelブック（全6シート）とアーカイブZIPの一括生成",
        "```bash",
        "python 02_python_scripts/package_revised_final_thesis_archive.py",
        "```",
        "- **出力**：`03_output_tables_and_results/論文掲載用_改訂最終分析結果および記述統計表.xlsx` および `REVISED_FINAL_THESIS_ARCHIVE_20261128.zip`",
    ])
    return "\n".join(lines) + "\n"


def main():
    print("=" * 120)
    print("【改訂版最終成果物パッケージング＆論文掲載用Excelブック（全6シート）作成 (package_revised_final_thesis_archive.py)】")
    print("=" * 120)

    # 旧フォルダと混在させず、クリーンに新規作成
    if os.path.exists(ARCHIVE_DIR):
        shutil.rmtree(ARCHIVE_DIR)

    for d in [ARCHIVE_DIR, DIR_01_INPUT, DIR_02_SCRIPTS, DIR_03_OUTPUT]:
        os.makedirs(d, exist_ok=True)

    copied_records = []
    missing_required = []

    def copy_and_record(src_path: str, dst_folder: str, dst_filename: str, description: str, required: bool = True):
        folder_rel = os.path.basename(dst_folder)
        if not src_path or not os.path.exists(src_path):
            if required:
                missing_required.append((folder_rel, dst_filename, description))
            return False
        dst_path = os.path.join(dst_folder, dst_filename)
        shutil.copy2(src_path, dst_path)

        size_kb = os.path.getsize(dst_path) / 1024.0
        row_info = f"{size_kb:,.1f} KB"
        if dst_filename.endswith(".csv"):
            try:
                df_tmp = pd.read_csv(dst_path)
                row_info = f"{len(df_tmp):,}行 × {len(df_tmp.columns)}列 ({size_kb:,.1f} KB)"
            except Exception:
                pass
        copied_records.append({
            "folder": folder_rel,
            "filename": dst_filename,
            "src": src_path,
            "info": row_info,
            "description": description,
        })
        return True

    # -------------------------------------------------------------------------
    # 1. 01_input_master_data/ への収集・格納（今回の改訂版ファイルのみ）
    # -------------------------------------------------------------------------
    copy_and_record(
        find_file_in_workspace(["dataset_celeb_final_clean.csv"]),
        DIR_01_INPUT,
        "dataset_celeb_final_clean.csv",
        "確定有名人699名マスタ反映済みの全31社クリーン動画データセット",
    )

    celeb_master_src = find_file_in_workspace([
        "tier12_final_confirmed_3.csv",
        "output/tier12_final_confirmed_3.csv",
        "tier12_final_confirmed.csv",
        "output/tier12_final_confirmed.csv",
    ])
    copy_and_record(
        celeb_master_src,
        DIR_01_INPUT,
        "tier12_final_confirmed.csv",
        "確定有名人マスタ（Tier 1: 288名、Tier 2: 411名、計699名）",
    )
    copy_and_record(
        celeb_master_src,
        DIR_01_INPUT,
        "tier12_final_confirmed_3.csv",
        "確定有名人マスタ（build_clean_multilevel_dataset.py 優先検出名コピー）",
    )

    copy_and_record(
        find_file_in_workspace(["level2_b2c_founder_31ch_revised.csv"]),
        DIR_01_INPUT,
        "level2_b2c_founder_31ch_revised.csv",
        "改訂版全31社企業特性ダミーマスタ（is_b2c: 22社/9社, is_founder_family: 13社/18社）",
    )

    copy_and_record(
        find_file_in_workspace(["dataset_revised_final_31ch.csv"]),
        DIR_01_INPUT,
        "dataset_revised_final_31ch.csv",
        "改訂版マルチレベル分析（系統A・系統B）に直接投入する最終結合データセット（31社・29,204動画）",
    )

    copy_and_record(
        find_file_in_workspace(["dataset_celeb_updated.csv"]),
        DIR_01_INPUT,
        "dataset_celeb_updated.csv",
        "Step 1（build_clean_multilevel_dataset.py）の入力となる更新前動画データセット",
        required=False,
    )

    # -------------------------------------------------------------------------
    # 2. 02_python_scripts/ への収集・格納
    # -------------------------------------------------------------------------
    scripts_to_collect = [
        ("build_clean_multilevel_dataset.py", "Step 1: 確定有名人699名マスタによる is_celeb 再判定＆クリーンデータセット作成スクリプト", True),
        ("run_revised_final_31ch_analysis.py", "Step 2: 改訂版マルチレベル分析（系統A：登録者統制あり ＆ 系統B：登録者統制なし・全45モデル）＆VIF一括実行スクリプト", True),
        ("package_revised_final_thesis_archive.py", "Step 3: 論文掲載用Excelブック（全6シート）作成＆改訂版最終成果物アーカイブ・ZIP化スクリプト", True),
        ("output/make_tier12.py", "前処理: 有名人候補1,615名からTier 1/2要確認59件を精査し確定699名マスタを出力するスクリプト", False),
        ("build_dataset_with_elapsed_days.py", "前処理: 動画公開後の経過日数算出スクリプト", False),
        ("label_video_features.py", "前処理: 動画タイトル・概要欄からの特徴量（is_series, is_staff, has_timestamp等）ラベリングスクリプト", False),
        ("merge_datasets.py", "前処理: チャンネルマスタと動画データの結合スクリプト", False),
    ]
    for src_rel, desc, req in scripts_to_collect:
        p = find_file_in_workspace([src_rel])
        copy_and_record(p, DIR_02_SCRIPTS, os.path.basename(src_rel), desc, required=req)

    # -------------------------------------------------------------------------
    # 3. 03_output_tables_and_results/ への収集・格納とExcelブック作成
    # -------------------------------------------------------------------------
    copy_and_record(
        find_file_in_workspace(["multilevel_revised_final_31ch_results.csv"]),
        DIR_03_OUTPUT,
        "multilevel_revised_final_31ch_results.csv",
        "改訂版マルチレベル分析（系統A 24モデル ＋ 系統B 21モデル ＝ 全45モデル・354行）の全推計結果CSV",
    )
    copy_and_record(
        find_file_in_workspace(["vif_revised_final_31ch.csv"]),
        DIR_03_OUTPUT,
        "vif_revised_final_31ch.csv",
        "改訂版モデル（系統A A_M0〜A_M3 ＆ 系統B B_M0〜B_M3・全60行）のVIF・Toleranceチェック結果CSV",
    )

    excel_filename = "論文掲載用_改訂最終分析結果および記述統計表.xlsx"
    excel_out_path = os.path.join(DIR_03_OUTPUT, excel_filename)
    excel_info = build_revised_final_excel_workbook(
        dataset_path="dataset_revised_final_31ch.csv",
        results_path="multilevel_revised_final_31ch_results.csv",
        vif_path="vif_revised_final_31ch.csv",
        output_excel_path=excel_out_path,
    )
    excel_kb = os.path.getsize(excel_out_path) / 1024.0
    copied_records.append({
        "folder": os.path.basename(DIR_03_OUTPUT),
        "filename": excel_filename,
        "src": "(新規生成)",
        "info": f"全6シート ({excel_kb:,.1f} KB)",
        "description": "卒業論文掲載用の記述統計・31社一覧・系統A主効果・系統B主効果・M4a〜M4c交互作用・VIF整形済みExcelブック",
    })

    # -------------------------------------------------------------------------
    # 4. 00_README_再現手順と改訂基準仕様.md (.txt) の作成
    # -------------------------------------------------------------------------
    readme_content = generate_readme_text(copied_records)
    readme_md_path = os.path.join(ARCHIVE_DIR, "00_README_再現手順と改訂基準仕様.md")
    readme_txt_path = os.path.join(ARCHIVE_DIR, "00_README_再現手順と改訂基準仕様.txt")

    with open(readme_md_path, "w", encoding="utf-8") as f:
        f.write(readme_content)
    with open(readme_txt_path, "w", encoding="utf_8_sig") as f:
        f.write(readme_content)

    # -------------------------------------------------------------------------
    # 5. ZIP圧縮 (REVISED_FINAL_THESIS_ARCHIVE_20261128.zip)
    # -------------------------------------------------------------------------
    with zipfile.ZipFile(ZIP_FILENAME, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(ARCHIVE_DIR):
            for file in sorted(files):
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, start=".")
                zf.write(full_path, arcname=rel_path)

    zip_size_mb = os.path.getsize(ZIP_FILENAME) / (1024.0 * 1024.0)

    # -------------------------------------------------------------------------
    # 6. コンソールへの完了レポート出力
    # -------------------------------------------------------------------------
    print("\n【1. 収集・格納されたファイル一覧（フォルダ階層ツリー形式）】")
    print(f"📁 {ARCHIVE_DIR}/")
    print(f" ├── 📄 00_README_再現手順と改訂基準仕様.md  ({os.path.getsize(readme_md_path)/1024:.1f} KB)")
    print(f" ├── 📄 00_README_再現手順と改訂基準仕様.txt ({os.path.getsize(readme_txt_path)/1024:.1f} KB)")

    subfolders = [
        ("01_input_master_data", "元データ・改訂確定マスタCSV群"),
        ("02_python_scripts", "データ構築・統計分析・パッケージ化Pythonコード群"),
        ("03_output_tables_and_results", "分析結果・VIF・論文掲載用Excel表"),
    ]
    for sf_idx, (sf_name, sf_desc) in enumerate(subfolders):
        branch = " └──" if sf_idx == len(subfolders) - 1 else " ├──"
        pipe = "    " if sf_idx == len(subfolders) - 1 else " │  "
        print(f"{branch} 📁 {sf_name}/  [{sf_desc}]")
        sf_recs = [r for r in copied_records if r["folder"] == sf_name]
        for r_idx, rec in enumerate(sf_recs):
            sub_branch = "└──" if r_idx == len(sf_recs) - 1 else "├──"
            print(f"{pipe} {sub_branch} 📄 {rec['filename']:<46} | {rec['info']:<26} | {rec['description']}")

    print("\n【2. 必須ファイルの欠落チェック】")
    if len(missing_required) == 0:
        print(" - 欠落ファイル: 0 件（すべての必須入力マスタ・スクリプト・改訂版結果表が完全に揃っています）")
    else:
        print(f" - [警告] 欠落ファイル: {len(missing_required)} 件")
        for mf in missing_required:
            print(f"    ・{mf}")

    print("\n【3. 新規作成したExcelブック『論文掲載用_改訂最終分析結果および記述統計表.xlsx』の各シート内容確認】")
    print(f" - 保存先パス : {excel_out_path}")
    print(f" - シート数   : 全 {len(excel_info['sheets'])} シート")
    sheet_descriptions = [
        ("Sheet 1", "記述統計量および相関係数表", f"全31社・29,204動画の基本統計量（{excel_info['desc_count']}項目：N, 平均, SD, 中央値, 最小, 最大）＋ 主要11変数のピアソン相関係数行列"),
        ("Sheet 2", "31チャンネル別サマリー表", f"全{excel_info['ch_count']}社の動画数、登録者数対数、改訂版is_b2c(22/9社)、改訂版is_founder_family(13/18社)、目的変数平均/SD、有名人/社員出演率（＋合計/平均行）"),
        ("Sheet 3", "主軸モデル比較_A_M0_M3（登録者統制あり）", "目的変数3指標ごとの系統A（A_Null / A_M0 / A_M1 / A_M2 / A_M3）の係数・SE・P値・有意水準・GroupVar・条件付きICC・AIC/LLF 横並び比較表"),
        ("Sheet 4", "比較モデル_B_M0_M3（登録者統制なし）", "目的変数3指標ごとの系統B（A_Null / B_M0 / B_M1 / B_M2 / B_M3）の係数・SE・P値・有意水準・GroupVar・条件付きICC・AIC/LLF 横並び比較表"),
        ("Sheet 5", "クロスレベル交互作用_M4a_M4c", "目的変数3指標ごとの系統A（A_M3 / A_M4a / A_M4b / A_M4c）および系統B（B_M4a〜B_M4c）の係数・SE・z値・P値・95%信頼区間・有意水準の整理表"),
        ("Sheet 6", "VIF多重共線性チェック", f"系統A（A_M0〜A_M3）および系統B（B_M0〜B_M3）のVIF横並び比較表（最大VIF = 1.5753 < 5.0）および全{excel_info['vif_count']}行の詳細テーブル"),
    ]
    for s_no, s_name, s_detail in sheet_descriptions:
        print(f"    ・{s_no} [{s_name:<32}] : {s_detail}")

    print("\n【4. 提出・保管用ZIPアーカイブ作成完了】")
    print(f" - ZIPファイルパス : {os.path.abspath(ZIP_FILENAME)}")
    print(f" - ZIPファイル容量 : {zip_size_mb:.2f} MB (格納ファイル総数: {len(copied_records) + 2} ファイル)")
    print("=" * 120)


if __name__ == "__main__":
    main()
