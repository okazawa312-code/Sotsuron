# 卒業論文 改訂版最終確定モデル 完全再現アーカイブ（REVISED_FINAL_THESIS_ARCHIVE_20261128）

- **パッケージ作成日時**: 2026-11-28 22:03:24
- **分析対象データ**: 日本の主要企業公式YouTubeチャンネル **全31社・29,204動画**（欠損除外0件・完全データ）
- **採用モデル仕様**: 階層線形モデル（線形混合効果モデル・ランダム切片モデル `statsmodels.formula.api.mixedlm`, `reml=True`）

---

## 1. 改訂された企業特性ダミー（Level 2）の定義と該当企業内訳

### ① 改訂版 BtoC主体企業ダミー（`is_b2c`：`1` = 22社［22,436動画］、`0` = 9社［6,768動画］）
- **定義基準**：
  1. **売上51%以上基準**：一般消費者向け（BtoC）売上高比率が過半（51%以上）を占める企業。
  2. **消耗品・高頻度接点基準**：一般消費者が日常的・反復的に購買・利用する最終消費財・小売・サービスを中核とし、法人向け（BtoB）や住宅設備・機関投資家向け等の比重が高い企業（またはBtoB/BtoC混合で法人・施工業者経由が主となる企業）を `0` に区分。
- **改訂に伴う区分整理**：
  - `is_b2c = 1`（22社）：ポーラ、トヨタイムズ、無印良品の家、任天堂、資生堂、クラシル、松井証券、ロペライオ、LUMIX、Yamaha Japan、DCM、ビックカメラ、本田技研工業、SUBARU、JR東日本、JAL、CapcomChannel、サンリオ、KDDI、楽天グループ、JR西日本、ヤマトグループ
  - `is_b2c = 0`（9社）：京セラ、Sky株式会社、シャープ、キヤノンMJ、LIXIL、クボタ、富士通、ソフトバンク公式ビジネスチャンネル、大和証券グループ

### ② 改訂版 創業家・オーナー系企業ダミー（`is_founder_family`：`1` = 13社［14,085動画］、`0` = 18社［15,119動画］）
- **定義基準**：
  1. **経営関与基準**：創業者本人または創業家一族が代表取締役・会長・社長・取締役等の経営陣として現在関与している企業。
  2. **議決権5%以上保有基準**：創業者・創業家一族または創業家資産管理会社・財団等が実質的に議決権の5%以上を保有する大株主として影響力を保持している企業。
- **改訂に伴う区分整理**：
  - `is_founder_family = 1`（13社）：ポーラ、トヨタイムズ、任天堂、クラシル、松井証券、ロペライオ、Sky株式会社、DCM、ビックカメラ、ソフトバンク公式ビジネスチャンネル、CapcomChannel、サンリオ、楽天グループ
  - `is_founder_family = 0`（18社）：無印良品の家、資生堂、京セラ、LUMIX、シャープ、キヤノンMJ、Yamaha Japan、LIXIL、本田技研工業、SUBARU、JR東日本、JAL、クボタ、富士通、大和証券グループ、KDDI、JR西日本、ヤマトグループ

---

## 2. 検証する2系統のモデル体系（系統A：登録者数統制あり ／ 系統B：登録者数統制なし）

- **Level 1（動画レベル説明変数：Within中心化［グループ平均中心化］5変数のみ）**:
  `is_series_within`, `is_staff_within`, `is_celeb_within`（Tier 1/2 確定699名マスタ＋自社経営陣除外安全弁適用）, `has_timestamp_within`, `log_duration_within`
- **系統A（主軸モデル：チャンネル登録者数対数 `log_subscribers` 統制あり版・8モデル × 3目的変数 ＝ 24モデル）**:
  - `A_Null`（`~ 1`）、`A_M0`（L1＋`log_subscribers`）、`A_M1`（＋`is_b2c`）、`A_M2`（＋`is_founder_family`）、`A_M3`（両方同時投入）、`A_M4a`（`A_M3`＋`is_celeb_within * is_b2c`）、`A_M4b`（`A_M3`＋`is_staff_within * is_b2c`）、`A_M4c`（`A_M3`＋`is_celeb_within * is_founder_family`）
  - **目的**：チャンネル登録者規模を一定にコントロールした上での純粋な直接効果およびクロスレベル・モデレーション効果を検証（再生回数 `log_views` において `is_b2c` は `A_M3` でも `+0.6870**` [$p=0.0445$] と5%有意の直接効果を維持）。
- **系統B（比較モデル：チャンネル登録者数対数統制なし版・7モデル × 3目的変数 ＝ 21モデル）**:
  - `B_M0`（L1のみ）、`B_M1`（＋`is_b2c`）、`B_M2`（＋`is_founder_family`）、`B_M3`（両方同時投入）、`B_M4a`、`B_M4b`、`B_M4c`
  - **目的**：企業特性がファン基盤（登録者数）の獲得を通じて発揮する累積的総効果を検証（再生回数 `log_views` の `B_M3` において `is_b2c` は `+1.3667***` [$p=0.0062$]、`is_founder_family` は `+0.9581**` [$p=0.0370$] と双方が有意）。

---

## 3. フォルダ構成と格納ファイル一覧

```text
REVISED_FINAL_THESIS_ARCHIVE_20261128/
├── 00_README_再現手順と改訂基準仕様.md
├── 00_README_再現手順と改訂基準仕様.txt
├── 01_input_master_data/          # 元データ・確定有名人マスタ・改訂版31社企業特性マスタ・改訂最終結合データセット
├── 02_python_scripts/             # データ構築・改訂版マルチレベル分析・VIF検証・Excel表出力の全Pythonコード
└── 03_output_tables_and_results/  # 推計結果CSV（全45モデル）・VIF結果CSV・論文掲載用Excelブック（全6シート）
```

### 各ファイルの役割詳細
| サブフォルダ | ファイル名 | 行数 / サイズ | 役割・内容の説明 |
| :--- | :--- | :--- | :--- |
| `01_input_master_data` | `dataset_celeb_final_clean.csv` | 29,204行 × 35列 (40,389.5 KB) | 確定有名人699名マスタ反映済みの全31社クリーン動画データセット |
| `01_input_master_data` | `tier12_final_confirmed.csv` | 699行 × 44列 (491.0 KB) | 確定有名人マスタ（Tier 1: 288名、Tier 2: 411名、計699名） |
| `01_input_master_data` | `tier12_final_confirmed_3.csv` | 699行 × 44列 (491.0 KB) | 確定有名人マスタ（build_clean_multilevel_dataset.py 優先検出名コピー） |
| `01_input_master_data` | `level2_b2c_founder_31ch_revised.csv` | 31行 × 4列 (1.0 KB) | 改訂版全31社企業特性ダミーマスタ（is_b2c: 22社/9社, is_founder_family: 13社/18社） |
| `01_input_master_data` | `dataset_revised_final_31ch.csv` | 29,204行 × 38列 (40,577.4 KB) | 改訂版マルチレベル分析（系統A・系統B）に直接投入する最終結合データセット（31社・29,204動画） |
| `01_input_master_data` | `dataset_celeb_updated.csv` | 29,204行 × 23列 (35,448.0 KB) | Step 1（build_clean_multilevel_dataset.py）の入力となる更新前動画データセット |
| `02_python_scripts` | `build_clean_multilevel_dataset.py` | 16.3 KB | Step 1: 確定有名人699名マスタによる is_celeb 再判定＆クリーンデータセット作成スクリプト |
| `02_python_scripts` | `run_revised_final_31ch_analysis.py` | 30.9 KB | Step 2: 改訂版マルチレベル分析（系統A：登録者統制あり ＆ 系統B：登録者統制なし・全45モデル）＆VIF一括実行スクリプト |
| `02_python_scripts` | `package_revised_final_thesis_archive.py` | 48.9 KB | Step 3: 論文掲載用Excelブック（全6シート）作成＆改訂版最終成果物アーカイブ・ZIP化スクリプト |
| `02_python_scripts` | `make_tier12.py` | 57.0 KB | 前処理: 有名人候補1,615名からTier 1/2要確認59件を精査し確定699名マスタを出力するスクリプト |
| `02_python_scripts` | `build_dataset_with_elapsed_days.py` | 6.8 KB | 前処理: 動画公開後の経過日数算出スクリプト |
| `02_python_scripts` | `label_video_features.py` | 4.5 KB | 前処理: 動画タイトル・概要欄からの特徴量（is_series, is_staff, has_timestamp等）ラベリングスクリプト |
| `02_python_scripts` | `merge_datasets.py` | 7.9 KB | 前処理: チャンネルマスタと動画データの結合スクリプト |
| `03_output_tables_and_results` | `multilevel_revised_final_31ch_results.csv` | 354行 × 25列 (162.1 KB) | 改訂版マルチレベル分析（系統A 24モデル ＋ 系統B 21モデル ＝ 全45モデル・354行）の全推計結果CSV |
| `03_output_tables_and_results` | `vif_revised_final_31ch.csv` | 60行 × 10列 (8.6 KB) | 改訂版モデル（系統A A_M0〜A_M3 ＆ 系統B B_M0〜B_M3・全60行）のVIF・Toleranceチェック結果CSV |
| `03_output_tables_and_results` | `論文掲載用_改訂最終分析結果および記述統計表.xlsx` | 全6シート (36.0 KB) | 卒業論文掲載用の記述統計・31社一覧・系統A主効果・系統B主効果・M4a〜M4c交互作用・VIF整形済みExcelブック |

---

## 4. ゼロからの完全再現手順（Step-by-Step 実行ガイド）

### 必要なPython環境・ライブラリ
- Python 3.9 以上（推奨: 3.10〜3.12）
- 必須パッケージ：
  ```bash
  pip install numpy pandas scipy statsmodels openpyxl
  ```

### Step 1：確定有名人マスタ（699名）に基づく `is_celeb` 再判定とクリーンデータセットの作成
```bash
python 02_python_scripts/build_clean_multilevel_dataset.py
```
- **入力**：`tier12_final_confirmed_3.csv`（または `tier12_final_confirmed.csv`）および `dataset_celeb_updated.csv`
- **出力**：`dataset_celeb_final_clean.csv`（29,204行 × 35列、`utf_8_sig`）

### Step 2：改訂版31社企業特性ダミー結合・系統A/系統Bマルチレベル分析（全45モデル）・VIFチェックの実行
```bash
python 02_python_scripts/run_revised_final_31ch_analysis.py
```
- **入力**：`dataset_celeb_final_clean.csv` および `level2_b2c_founder_31ch_revised.csv`
- **出力**：
  1. `dataset_revised_final_31ch.csv`（29,204行 × 38列、`utf_8_sig`）
  2. `vif_revised_final_31ch.csv`（系統A・系統B 全60行、最大VIF = 1.5753 < 5.0、`utf_8_sig`）
  3. `multilevel_revised_final_31ch_results.csv`（全45モデル・354行、`utf_8_sig`）

### Step 3：論文掲載用Excelブック（全6シート）とアーカイブZIPの一括生成
```bash
python 02_python_scripts/package_revised_final_thesis_archive.py
```
- **出力**：`03_output_tables_and_results/論文掲載用_改訂最終分析結果および記述統計表.xlsx` および `REVISED_FINAL_THESIS_ARCHIVE_20261128.zip`
