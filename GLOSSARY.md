# 詞彙表

`PNLRebalance`（Pine）和 `dashboard/`（Python、網頁）對每個詞用同一個算法。定義照 `PNLRebalance` 現行算法記錄。要改任何一個算法，Pine 和 Python 兩邊在同一次變更裡一起改，並更新這張表。

金額以台幣為準。美金項目乘上美金兌台幣匯率（Pine 的 `pUsd_Twd`）換算。

## 資產與負債

| 詞 | 定義 | Pine 變數 |
|---|---|---|
| 可用現金 | 四個銀行帳戶 + BITO 餘額 + 各交易所的美金餘額 | `totalCash` = `totalCashTwd` + `totalCashUsd` |
| 投資部位 | 台股市值 + 美股市值 + 加密資產市值 | `totalSpeculationAssets` |
| 總資產 | 可用現金 + 投資部位。不扣負債 | `totalAssets` |
| 總負債 | 試算表裡所有 `DEBT*` 項目的加總，以負數記錄 | `allDebt`（常數 `DEBT`） |
| 淨資產 | 總資產 + 總負債 | 精簡監控的 `淨資產` |
| 負債比 | 總負債的絕對值 ÷ 總資產 | 精簡監控的 `負債比` |
| 類別 | 現金、台股、美股、加密資產四種。鍵值是 `cash`、`tw`、`us`、`crypto` | `dashboardCategoryColor` |

交易所裡的美金（`EXCHANGE_USD`）算現金，不算加密資產。

## 成本與損益

| 詞 | 定義 | Pine 變數 |
|---|---|---|
| 台股成本 | 台股的淨投入：0050 買進總額 − 賣出收入。賣出的錢視為回到銀行，所以會從成本扣掉；全部賣出且有獲利時是負數，數值等於負的已實現損益 | `ALL_STOCKS_COST`（`_0050_COST`、`_0050_INCOME`） |
| 幣圈成本 | 從銀行轉進幣圈和美股的本金，手動維護。台股賣出的錢如果再轉進幣圈或美股，要加在這裡 | `ALL_CRYPTO_COST` |
| 成本 | 台股成本 + 幣圈成本 − BITO 餘額 − 交易所美金餘額。意思是目前還放在投資裡的本金。美股本金不另外加，因為那筆錢來自幣圈，已經算在幣圈成本裡 | `allCost` |
| 績效損益 | 投資部位 − 成本 + VISA 卡餘額 | `speculationPNL`（`VISA_AVAL`） |
| 報酬率 | 績效損益 ÷ 成本 | `speculationPNLRatio` |
| 持有數量 | 買進數量 − 賣出數量 | `INPUT_*_POSITION` |
| 持有成本 | 總投入 ×（1 − 賣出數量 ÷ 買進數量），無條件進位到整數。買進數量是 0 時為 0 | `INPUT_*_COST` |
| 持有損益 | 單一資產的現值 − 持有成本 | 各資產的 `pnl` |
| 持有報酬率 | 持有損益 ÷ 持有成本 | 各資產的 `pnlPercent` |
| 今日損益 | 現在的績效損益 − 用各報價基準價算出的績效損益。基準價：0050、MSTR 和匯率是昨日收盤，加密資產是 24 小時前。各資產的今日是現值的增減（含匯率）；現金那份是美金現金和 VISA 餘額跟著匯率的增減。只在網頁上算（`dashboard/snapshot.py` 的 `today_moves`） | 沒有，Pine 不顯示 |
| 已實現損益 | 賣出收入 −（總投入 − 持有成本） | 各資產的 realized PNL |
| 加密資產合計報酬率 | 五個主要幣種的持有損益加總 ÷ 持有成本加總 | 加密資產類別列 |
| 損益紀錄 | 每週同步寫入的一筆績效損益，台幣 | `rdArray` |

## 配置與再平衡

| 詞 | 定義 | Pine 變數 |
|---|---|---|
| 目前占比 | 該項現值 ÷ 總資產。分母是總資產，不是淨資產 | `nowRatio` |
| 目標占比 | 目標比例層層相乘。現金 20%、投資 80%；投資裡加密資產 90%、台股 5%、美股 5%；加密資產裡 BTC 50%、ETH 20%、ADA 10%、BNB 10%、CRO 10%。例如 BTC 是 80% × 90% × 50% = 36% | `CASH_RATIO`、`SPECULATION_RATIO`、`CRYPTO_RATIO`、`TW_STOCKS_RATIO`、`US_STOCKS_RATIO`、`*_CRYPTO_RATIO` |
| 偏離 | 目前占比 − 目標占比，單位是百分點 | deviation |
| 相對偏離 | 偏離 ÷ 目前占比，取絕對值。目前占比是 0 時沒有值 | relative deviation |
| 提示門檻 | 相對偏離達到這個比例時，再平衡提示變色。股票 30%、加密資產 15% | `INPUT_STOCK_JUDGE_RATIO`、`INPUT_CRYPTO_JUDGE_RATIO` |
| 再平衡金額 | 總資產 × 目標占比 − 現值。正數要加碼，負數要減碼 | `rebalanceValue`、`*Rebalance` |
| 再平衡數量 | 再平衡金額的絕對值 ÷ 價格。美金計價的資產先除以匯率 | 再平衡欄 |

提示門檻在 Pine 是輸入欄位的預設值，Python 另外寫了同樣的 30 和 15。其餘數字 Python 都從 `PNLRebalance` 讀。
