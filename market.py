# -*- coding: utf-8 -*-
# V22 ETF 擴充：新增 XLU、CIBR、HACK、BUG、XLC、XLB；保留 XLV 並強化既有 XLK OCC 快照。
# V22: 新增 IDGT、ALAB、PANW、NET、CRWD、ZS、OKTA。
# 延續 V21: XSW、XLE、XLF、XLI、XLP、XLV、XLY、XOP、ARTY。
# 延續 V20: CRDO、BE、QCOM、DELL、LITE、COHR、GLW、NOK、SNDK、STX、WDC、SKHY、VRT、NBIS、ORCL、CRWV、IREN。
# 延續 V19: DIA、BRK.B、ANT、AMD、SPCX、MRVL、AVGO、INTC、MU。
# 延續 V18: TXO 買權 BC/SC 與賣權 BP/SP 使用同一份期交所下載，分開計算未平倉金額。
"""V22 | Colab 單 Cell：台股七組＋美股七十八組 P/C OI，含七十組 OCC 個別標的。
US_ONLY=False：台股7＋美股78＝85張預設圖；True：只執行美股78張。
原六組、自選股及 TSM、EWT、XSD、VIX、VIXW、QQQ、VOO、LSCC、NVDA、GOOG、MSFT、META、TSLA、AMZN、AAPL、IWM、BAI、MAGS、DISK、DRAM、LAZR、LYTE、DIA、BRK.B、ANT、AMD、SPCX、MRVL、AVGO、INTC、MU、CRDO、BE、QCOM、DELL、LITE、COHR、GLW、NOK、SNDK、STX、WDC、SKHY、VRT、NBIS、ORCL、CRWV、IREN、XSW、XLE、XLF、XLI、XLP、XLV、XLY、XOP、ARTY、IDGT、ALAB、PANW、NET、CRWD、ZS、OKTA、XLU、CIBR、HACK、BUG、XLC、XLB：Half on a Double 歷史；七十組 OCC Series Search 快照獨立曲線，三張 OCC 市場彙總歷史。VIX 與 VIX+VIXW 分開，不拼接來源。
OCC 個別商品沒有已確認歷史下載；市場彙總預設下載近24個月；個股歷史最長三年。快照記錄擷取日及 UTC 時間；股價 Yahoo Finance。
原台股歷史評論如下，僅為原程式保留的 2026/11/03 文字，非即時報告：

📊 台指選擇權 Put/Call Ratio 白話解讀（2026/11/03）

🔹 什麼是 P/C？
它是 Put 未平倉口數除以 Call 未平倉口數。台股很多人靠賣 Put 收權利金，所以 P/C 高代表下面有人撐著，反而偏多；P/C 低代表撐盤的人撤了。

🔹 平常落在哪裡？（2020 年以來）
・中位數大約 111%，大部分時間在 82%～150% 之間。
・多頭時常常在 120%～200%，空頭或修正時會掉到 100% 以下。

🔹 今天的位置
・今天是 47.77%，是 2020 年以來最低，2005 年以來也只有大約 1% 的日子比今天更低。
・P/C 從 10 月的高點一路往下掉，代表撐盤的人大多已經退場，這和這波下跌對得上。

🔹 歷史上 P/C 極低（<60%）一共 11 次，大致有兩種
1️. 之前已經急跌，前 20 天跌超過 12%：大多接近短線底部或波段底部，例如 2010、2022、2024/08、2025/04，事後反彈都很明顯。
2️. 跌得還不深，P/C 就先掉下來：後面通常還會再跌大約一成，例如 2005、2008/01、2015。
⚠️ 反例是 2008/06，P/C 極低之後又跌了兩成多（金融海嘯）。
"""
import io
import os
import json
import unicodedata
import re
import sys
import time
import zipfile
import subprocess
from pathlib import Path
from datetime import datetime
from html import escape as esc
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
from plotly.utils import PlotlyJSONEncoder

# ========================== 設定 ==========================
YEARS = 3
CONTRACT = 'TXO'  # 臺指選擇權；分析買權及賣權的未平倉契約金額
INSTITUTIONS = ('外資', '投信', '自營商')  # 「自營」= 期交所身份別「自營商」
OUT = Path(os.environ.get('DATA_DIR', '.cache')).resolve()
OUT.mkdir(parents=True, exist_ok=True)
CACHE = OUT / 'taifex_txo_3in1_cache_v13_put_call'
CACHE.mkdir(parents=True, exist_ok=True)
TODAY = pd.Timestamp(datetime.now(ZoneInfo('Asia/Taipei')).date())
START = TODAY - pd.DateOffset(years=YEARS)
URL_TAIFEX = 'https://www.taifex.com.tw/cht/3/callsAndPutsDateDown'
URL_TAIFEX_VIEW = 'https://www.taifex.com.tw/cht/3/dlCallsAndPutsDateView'
URL_TAIFEX_QUERY = 'https://www.taifex.com.tw/cht/3/callsAndPutsDate'
URL_TAIFEX_EXCEL = 'https://www.taifex.com.tw/cht/3/callsAndPutsDateExcel'
URL_TAIFEX_LATEST_API = ('https://openapi.taifex.com.tw/v1/'
                         'MarketDataOfMajorInstitutionalTradersDetailsOfCallsAndPutsBytheDate')
URL_PC = 'https://www.taifex.com.tw/cht/3/pcRatioDown'
URL_TWSE = 'https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK'
CHART_COLORS = ('#2665C7', '#15916F', '#C83C50', '#E08919')
PC_COLORS = ('#7754BC', '#E08919')  # P/C 左軸、加權右軸
PC_NAME = 'P/C 未平倉比率'

session = requests.Session()
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36',
    'Accept-Language': 'zh-TW,zh;q=0.9,en;q=0.8',
})
retries = Retry(total=2, connect=2, read=2, backoff_factor=0.8,
                status_forcelist=[429, 500, 502, 503, 504],
                allowed_methods=frozenset(['POST', 'GET']))
session.mount('https://', HTTPAdapter(max_retries=retries))


def parse_date(value):
    if pd.isna(value):
        return pd.NaT
    s = str(value).replace('年', '/').replace('月', '/').replace('日', '').strip()
    nums = re.findall(r'\d+', s)
    try:
        if len(nums) >= 3:
            y, m, d = map(int, nums[:3])
        elif len(nums) == 1 and len(nums[0]) in (7, 8):
            raw = nums[0]
            y, m, d = int(raw[:-4]), int(raw[-4:-2]), int(raw[-2:])
        else:
            return pd.NaT
        if y < 1911:
            y += 1911
        return pd.Timestamp(year=y, month=m, day=d)
    except (ValueError, OverflowError):
        return pd.NaT


def to_number(value):
    if pd.isna(value):
        return float('nan')
    s = str(value).strip().replace(',', '').replace(' ', '')
    if s in ('', '-', '--', '－', 'N/A', 'nan', 'NaN'):
        return float('nan')
    return pd.to_numeric(s, errors='coerce')


def find_column(df, *possible_names):
    for n in possible_names:
        for c in df.columns:
            if n in str(c):
                return c
    raise ValueError(f'找不到欄位 {possible_names}；收到欄位：{list(df.columns)}')


def decode_taifex_csv(content):
    if content.lstrip().lower().startswith((b'<!doctype html', b'<html')):
        raise ValueError('期交所回傳 HTML 而非 CSV（可能被限流／網站改版）')
    for encoding in ('utf-8-sig', 'cp950', 'big5'):
        try:
            txt = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        rows = txt.splitlines()
        header_idx = next((i for i, row in enumerate(rows)
                           if '日期' in row and '商品名稱' in row and ('買賣權別' in row or '買賣權' in row)), None)
        if header_idx is None:
            continue
        try:
            df = pd.read_csv(io.StringIO('\n'.join(rows[header_idx:])), dtype=str,
                             on_bad_lines='skip')
            df.columns = [re.sub(r'\s+', '', str(c).replace('\ufeff', '')) for c in df.columns]
            return df
        except pd.errors.ParserError:
            continue
    raise ValueError('期交所回傳 CSV 欄位或編碼不符預期，請檢查網站回應')


def normalize_institution(value):
    """期交所歷史 CSV 名稱可能是「外資」「外資及陸資」或含特殊空格。"""
    if pd.isna(value):
        return None
    s = unicodedata.normalize('NFKC', str(value))
    s = re.sub(r'[\s\u200b\u200e\u200f\ufeff]+', '', s)
    if s in ('自營商', '自營', 'Dealer', 'Dealers', 'DEALERS'):
        return '自營商'
    if s in ('投信', '投信公司', 'InvestmentTrust', 'InvestmentTrustCompanies', 'INVESTMENTTRUST'):
        return '投信'
    if (s.startswith('外資') or s.upper() in ('陸資', 'FINI', 'FOREIGNINVESTORS', 'FOREIGNINSTITUTIONALINVESTORS')) and '自營' not in s:
        return '外資'
    return None


# ================== TXO 三大法人 Put(BP/SP) + Call(BC/SC) ==================
# 兩個權別共用每月期交所『選擇權買賣權分計』資料（非重抓兩份）。
# 原始金額是千元，除以 100000 換算為億元。
TXO_COLS = ['日期', '權別', '身份別', '買方未平倉金額(億元)', '賣方未平倉金額(億元)']
TAIFEX_DIAGNOSTICS = []


def empty_txo():
    return pd.DataFrame(columns=TXO_COLS)


def normalize_option(value):
    text = unicodedata.normalize('NFKC', str(value)).upper().replace(' ', '')
    if '賣權' in text or text in ('PUT', 'P'):
        return 'Put'
    if '買權' in text or text in ('CALL', 'C'):
        return 'Call'
    return None


def parse_txo_both_all(df):
    """同一份 CSV 同時解析 TXO 買權、賣權與三大法人，保留來源金額空值。"""
    if df.empty:
        return empty_txo()
    date_col = find_column(df, '日期')
    prod_col = find_column(df, '商品名稱')
    cp_col = find_column(df, '買賣權別', '買賣權', '權別')
    inst_col = find_column(df, '身份別', '身分別')
    buyer_col = find_column(df, '買方未平倉契約金額')
    seller_col = find_column(df, '賣方未平倉契約金額')

    raw = df.copy()
    # 官網 CSV 可能用空白代表同商品／權別的下一筆法人。
    for c in (date_col, prod_col, cp_col):
        raw[c] = raw[c].replace(r'^\s*$', pd.NA, regex=True).ffill()
    raw['日期'] = raw[date_col].apply(parse_date)
    raw['權別'] = raw[cp_col].apply(normalize_option)
    raw['身份別'] = raw[inst_col].apply(normalize_institution)
    match = raw[prod_col].fillna('').astype(str).str.contains('臺指選擇權|台指選擇權|TXO', regex=True, case=False)
    raw = raw.loc[match & raw['權別'].isin(['Put', 'Call']) & raw['身份別'].isin(INSTITUTIONS)].copy()
    if raw.empty:
        raise ValueError('CSV 未找到 TXO 買權／賣權 × 外資／投信／自營商')
    raw['買方未平倉金額(億元)'] = raw[buyer_col].apply(to_number) / 100000.0
    raw['賣方未平倉金額(億元)'] = raw[seller_col].apply(to_number) / 100000.0
    raw = raw.dropna(subset=['日期'])
    # 若同一日重複資料列，依期交所公布的單一權別／法人彙總。
    raw = (raw.groupby(['日期', '權別', '身份別'], as_index=False)
           [['買方未平倉金額(億元)', '賣方未平倉金額(億元)']].sum(min_count=1))
    return raw[TXO_COLS].sort_values(['日期', '權別', '身份別']).reset_index(drop=True)


def check_txo_range(df, begin, end, label):
    """絕不把預設的最新日期表冒充指定歷史區間，也不以交易金額冒充 OI。"""
    if df.empty:
        raise ValueError(label + '：回傳空表')
    outside = ~df['日期'].between(begin, end)
    if outside.any():
        vals = df.loc[outside, '日期'].dt.strftime('%Y-%m-%d').unique().tolist()
        raise ValueError(label + f'：日期不符 {vals[:4]}，拒絕當作歷史資料')
    if not df['身份別'].isin(INSTITUTIONS).any():
        raise ValueError(label + '：缺三大法人身份別')
    if df[['買方未平倉金額(億元)', '賣方未平倉金額(億元)']].isna().all().all():
        raise ValueError(label + '：未平倉金額皆為空值')
    return df


def _taifex_request_csv(begin, end, multipart=False):
    payload = {'queryStartDate': begin.strftime('%Y/%m/%d'),
               'queryEndDate': end.strftime('%Y/%m/%d'), 'commodityId': CONTRACT}
    headers = {'Referer': URL_TAIFEX_VIEW, 'Origin': 'https://www.taifex.com.tw',
               'Accept': 'text/csv,application/octet-stream,*/*'}
    if multipart:
        resp = session.post(URL_TAIFEX, files={k: (None, v) for k, v in payload.items()},
                            headers=headers, timeout=55, allow_redirects=True)
    else:
        resp = session.post(URL_TAIFEX, data=payload, headers=headers, timeout=55,
                            allow_redirects=True)
    resp.raise_for_status()
    try:
        parsed = parse_txo_both_all(decode_taifex_csv(resp.content))
    except Exception as exc:
        peek = resp.content[:140].decode('utf-8', errors='replace')
        raise ValueError(f'{exc}；status={resp.status_code}；type={resp.headers.get("Content-Type", "")}; '
                         f'final_url={resp.url}; peek={peek!r}') from exc
    parsed = parsed.loc[parsed['日期'].between(begin, end)].reset_index(drop=True)
    return check_txo_range(parsed, begin, end, '官方 CSV')


def parse_taifex_query_html(content, requested_day):
    """單日官方查詢 HTML：解析 TXO 全部權別，且必須比對確切的結果日期。"""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(content, 'html.parser')
    body = soup.get_text(' ', strip=True)
    dates = re.findall(r'日期\s*[:：]?\s*(20\d{2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{1,2})', body)
    if requested_day not in [parse_date(s.replace(' ', '')) for s in dates]:
        raise ValueError(f'HTML 結果日期非要求的 {requested_day:%Y/%m/%d}，拒用預設最新日')
    rows = []
    for table in soup.find_all('table'):
        content_txt = table.get_text(' ', strip=True)
        if not re.search('臺指選擇權|台指選擇權|TXO', content_txt):
            continue
        if not ('買權' in content_txt or '賣權' in content_txt):
            continue
        last_prod, last_cp = None, None
        for tr in table.find_all('tr'):
            cells = tr.find_all('td', recursive=False)
            if len(cells) < 12:
                continue
            values = [c.get_text(' ', strip=True) for c in cells]
            for v in values[:5]:
                if re.search(r'臺指選擇權|台指選擇權|\bTXO\b', v, re.I):
                    last_prod = 'TXO'
                elif '選擇權' in v:
                    last_prod = None
                choice = normalize_option(v)
                if choice:
                    last_cp = choice
            inst = next((normalize_institution(v) for v in values[:6]
                         if normalize_institution(v) in INSTITUTIONS), None)
            if last_prod != 'TXO' or last_cp not in ('Put', 'Call') or not inst:
                continue
            numbers = [v for v in values if re.fullmatch(r'[-+]?\d[\d,]*(?:\.\d+)?|[-－—]+', v)]
            if len(numbers) < 12:
                continue
            last_12 = numbers[-12:]
            bp, sp = to_number(last_12[7]), to_number(last_12[9])
            if pd.isna(bp) and pd.isna(sp):
                continue
            rows.append({'日期': requested_day, '權別': last_cp, '身份別': inst,
                         '買方未平倉金額(億元)': bp / 100000.,
                         '賣方未平倉金額(億元)': sp / 100000.})
    if not rows:
        raise ValueError('HTML 沒找到 TXO 買權／賣權的法人未平倉金額')
    return check_txo_range(pd.DataFrame(rows).drop_duplicates(
        ['日期', '權別', '身份別'], keep='first'), requested_day, requested_day, '官方 HTML')


def _taifex_daily_html(day):
    payload = {'queryDate': day.strftime('%Y/%m/%d'), 'commodityId': CONTRACT}
    headers = {'Referer': URL_TAIFEX_QUERY, 'Origin': 'https://www.taifex.com.tw'}
    errors = []
    for url in (URL_TAIFEX_QUERY, URL_TAIFEX_EXCEL):
        try:
            resp = session.post(url, data=payload, headers=headers, timeout=42)
            resp.raise_for_status()
            return parse_taifex_query_html(resp.content, day)
        except Exception as exc:
            errors.append(f'{url.rsplit("/", 1)[-1]}: {str(exc)[:100]}')
    raise ValueError('; '.join(errors))


def _pick_column(df, *names):
    norm = lambda s: re.sub(r'[\s_()\-－/]', '', str(s)).lower()
    keys = {norm(c): c for c in df.columns}
    return next((keys[norm(n)] for n in names if norm(n) in keys), None)


def _taifex_openapi_latest(expected_day):
    """OpenAPI 只許作為當期交易日備援，欄位必須是未平倉金額。"""
    r = session.get(URL_TAIFEX_LATEST_API, headers={'Accept': 'application/json'}, timeout=35)
    r.raise_for_status()
    try:
        data = r.json()
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [])
        if not isinstance(data, list) or not data:
            raise ValueError('OpenAPI 非非空陣列')
        tab = pd.DataFrame(data)
    except Exception:
        if r.content.lstrip().lower().startswith((b'<html', b'<!doctype')):
            raise ValueError('OpenAPI 回傳 HTML')
        decoded = None
        for enc in ('utf-8-sig', 'cp950', 'big5'):
            try:
                decoded = r.content.decode(enc)
                break
            except UnicodeDecodeError:
                pass
        if decoded is None:
            raise ValueError('OpenAPI 內容無法解碼')
        tab = pd.read_csv(io.StringIO(decoded), dtype=str)
    dt = _pick_column(tab, '日期', 'Date', 'TradeDate', 'TradingDate')
    prod = _pick_column(tab, '商品名稱', '商品', 'Commodity', 'Contract', 'ContractName', 'ContractCode')
    cp = _pick_column(tab, '買賣權別', '買賣權', '權別', 'CallPut', 'CallPutType', 'PutCall', 'CallOrPut')
    inst = _pick_column(tab, '身份別', '身分別', 'Item', 'Identity', 'TraderType', 'Trader')
    bp = _pick_column(tab, '買方未平倉契約金額(千元)', '買方未平倉契約金額',
                      'BuyOpenInterestContractValue', 'BuyOpenInterestAmount',
                      'LongOpenInterestContractValue', 'LongOpenInterestAmount')
    sp = _pick_column(tab, '賣方未平倉契約金額(千元)', '賣方未平倉契約金額',
                      'SellOpenInterestContractValue', 'SellOpenInterestAmount',
                      'ShortOpenInterestContractValue', 'ShortOpenInterestAmount')
    if any(c is None for c in (dt, prod, cp, inst, bp, sp)):
        raise ValueError(f'OAS 欄名尚未對應：{list(tab.columns)[:18]}，不猜測金額欄')
    aligned = pd.DataFrame({'日期': tab[dt], '商品名稱': tab[prod], '買賣權別': tab[cp],
                            '身份別': tab[inst], '買方未平倉契約金額': tab[bp],
                            '賣方未平倉契約金額': tab[sp]})
    parsed = parse_txo_both_all(aligned)
    # range 是確切日期，不可用其他日期替代。
    return check_txo_range(parsed, expected_day, expected_day, '官方 OAS（最新日）')


def fetch_txo_range(begin, end, allow_html=False, verbose=False):
    errors = []
    for multipart in (False, True):
        try:
            df = _taifex_request_csv(begin, end, multipart=multipart)
            if verbose:
                print(f'  ✅ {begin:%m/%d}～{end:%m/%d} {"multipart" if multipart else "form"}: {len(df)} 筆')
            return df
        except Exception as exc:
            errors.append(f'{"multipart" if multipart else "form"}: {str(exc)[:120]}')
            time.sleep(.7)
    if allow_html and begin == end:
        try:
            return _taifex_daily_html(begin)
        except Exception as exc:
            errors.append('官方 HTML: ' + str(exc)[:120])
        if (TODAY - begin).days <= 5:
            try:
                return _taifex_openapi_latest(begin)
            except Exception as exc:
                errors.append('官方 OpenAPI: ' + str(exc)[:110])
    detail = ' | '.join(errors)
    TAIFEX_DIAGNOSTICS.append((begin, end, detail))
    if verbose:
        print(f'  ⚠️ {begin:%m/%d}～{end:%m/%d} {detail[:260]}')
    return empty_txo()


def _local_txo_csv(period, begin, end):
    """Colab /content 中期交所原始 CSV，與官網下載同樣解析買權和賣權。"""
    month_tag = period.start_time.strftime('%Y%m')
    for file in (OUT / f'TXO_options_{month_tag}.csv',
                 OUT / f'TXO_put_{month_tag}.csv',
                 OUT / f'callsAndPutsDate_{month_tag}.csv'):
        if file.exists():
            try:
                df = parse_txo_both_all(decode_taifex_csv(file.read_bytes()))
                df = df.loc[df['日期'].between(begin, end)].reset_index(drop=True)
                if not df.empty:
                    print(f'  📁 {file.name}：{len(df)} 列，權別：{sorted(df["權別"].unique())}')
                    return df
            except Exception as exc:
                print(f'  ⚠️ 本機 CSV {file.name} 不符格式：{str(exc)[:120]}')
    return empty_txo()


def fetch_option_month(period):
    begin = max(period.start_time.normalize(), START)
    end = min(period.end_time.normalize(), TODAY)
    if begin > end:
        return empty_txo()
    cache_file = CACHE / f'put_call_all_{period}.pkl'
    if cache_file.exists() and period != TODAY.to_period('M'):
        cached = pd.read_pickle(cache_file)
        if set(TXO_COLS).issubset(cached.columns) and set(('Call', 'Put')).issubset(cached['權別'].unique()):
            return cached.loc[cached['日期'].between(begin, end)].copy()
    manual = _local_txo_csv(period, begin, end)
    if not manual.empty and {'Call', 'Put'}.issubset(set(manual['權別'])):
        return manual
    if not manual.empty:
        print(f'  ℹ️ {period} 本機 CSV 僅有 {sorted(manual["權別"].unique())}，嘗試官網補齊另一權別。')
    df = fetch_txo_range(begin, end)
    if not manual.empty:
        pieces = [manual] + ([df] if not df.empty else [])
        df = (pd.concat(pieces, ignore_index=True)
              .drop_duplicates(['日期', '權別', '身份別'], keep='last').reset_index(drop=True))
    full_month_ok = not df.empty and set(('Call', 'Put')).issubset(set(df['權別']))
    if df.empty or not full_month_ok:
        print(f'  ℹ️ {period} 整月不完整，改用每 7 日區間補抓')
        chunks = [df] if not df.empty else []
        day = begin
        while day <= end:
            stop = min(day + pd.Timedelta(days=6), end)
            one = fetch_txo_range(day, stop)
            if not one.empty:
                chunks.append(one)
            day = stop + pd.Timedelta(days=1)
            time.sleep(.55)
        if chunks:
            df = (pd.concat(chunks, ignore_index=True)
                  .sort_values(['日期', '權別', '身份別'])
                  .drop_duplicates(['日期', '權別', '身份別'], keep='last').reset_index(drop=True))
    if df.empty:
        print(f'  ⚠️ {period} 期交所 CSV 下載失敗；缺值不以 0 代替')
    if full_month_ok and period != TODAY.to_period('M'):
        df.to_pickle(cache_file)
    return df


def backfill_txo_from_pc(options, pc_raw, indices):
    """先對照官方 P/C 與加權實際交易日，只回補當月兩種權別缺失。"""
    ref = pc_raw if not pc_raw.empty else indices
    if ref.empty:
        return options
    current = TODAY.to_period('M')
    begin = max(current.start_time.normalize(), START)
    days = sorted(set(ref.loc[ref['日期'].between(begin, TODAY), '日期']))
    if not days:
        return options
    existing = set(zip(options['日期'], options['權別'], options['身份別'])) if not options.empty else set()
    missing = [day for day in days if any((day, kind, who) not in existing
                                         for kind in ('Put', 'Call') for who in INSTITUTIONS)]
    if not missing:
        print(f'  ✅ {current} Put/Call 兩種權別已覆蓋 {len(days)} 個交易日。')
        return options
    print(f'  🔍 {current} Put/Call 法人資料缺 {len(missing)}/{len(days)} 個交易日，逐日補抓。')
    chunks = [options] if not options.empty else []
    fixed = 0
    for day in missing:
        found = fetch_txo_range(day, day, allow_html=True)
        if not found.empty:
            chunks.append(found)
            fixed += 1
        time.sleep(.5)
    if chunks:
        options = (pd.concat(chunks, ignore_index=True)
                   .sort_values(['日期', '權別', '身份別'])
                   .drop_duplicates(['日期', '權別', '身份別'], keep='last').reset_index(drop=True))
    print(f'  📌 當月補回 {fixed}/{len(missing)} 個交易日；其餘保留空值。')
    return options


def fetch_twii_month(period):
    cache_file = CACHE / f'twii_{period}.pkl'
    if cache_file.exists() and period != TODAY.to_period('M'):
        return pd.read_pickle(cache_file)
    try:
        resp = session.get(URL_TWSE, params={
            'date': period.start_time.strftime('%Y%m%d'), 'response': 'json'
        }, timeout=40)
        resp.raise_for_status()
        response = resp.json()
        if not response.get('data'):
            return pd.DataFrame()
        raw = pd.DataFrame(response['data'], columns=response['fields'])
        date_col = find_column(raw, '日期')
        idx_col = find_column(raw, '發行量加權股價指數')
        df = pd.DataFrame({
            '日期': raw[date_col].apply(parse_date),
            '加權指數': raw[idx_col].apply(to_number),
        }).dropna(subset=['日期', '加權指數'])
        if not df.empty and period != TODAY.to_period('M'):
            df.to_pickle(cache_file)
        return df
    except Exception as err:
        print(f'  ⚠️ 證交所 {period} 失敗：{str(err)[:120]}')
        return pd.DataFrame()



# ====================== TXO Put/Call 未平倉量比 ======================
PC_COLUMNS = ['日期', '賣權未平倉量', '買權未平倉量', 'P/C未平倉比率(%)']


def parse_pc_ratio_csv(content):
    """官方 pcRatioDown CSV；只使用「未平倉量」，不誤用成交量比率。"""
    if content.lstrip().lower().startswith((b'<!doctype html', b'<html')):
        raise ValueError('期交所 P/C 端點回傳 HTML，非 CSV')
    parsed = None
    for enc in ('utf-8-sig', 'cp950', 'big5'):
        try:
            decoded = content.decode(enc)
        except UnicodeDecodeError:
            continue
        lines = decoded.splitlines()
        start_at = next((i for i, row in enumerate(lines)
                         if '日期' in row and '賣權未平倉量' in row and '買權未平倉量' in row), None)
        if start_at is None:
            continue
        parsed = pd.read_csv(io.StringIO('\n'.join(lines[start_at:])),
                             dtype=str, index_col=False, on_bad_lines='skip')
        parsed.columns = [re.sub(r'\s+', '', str(c).replace('\ufeff', '')) for c in parsed.columns]
        break
    if parsed is None:
        raise ValueError('無法識別 P/C CSV 欄位或文字編碼')
    if parsed.empty:
        return pd.DataFrame(columns=PC_COLUMNS)

    date_col = find_column(parsed, '日期')
    put_col = find_column(parsed, '賣權未平倉量')
    call_col = find_column(parsed, '買權未平倉量')
    official_col = find_column(parsed, '買賣權未平倉量比率')
    df = pd.DataFrame({
        '日期': parsed[date_col].apply(parse_date),
        '賣權未平倉量': parsed[put_col].apply(to_number),
        '買權未平倉量': parsed[call_col].apply(to_number),
        '官網P/C(%)': parsed[official_col].apply(to_number),
    })
    df = df.dropna(subset=['日期', '賣權未平倉量', '買權未平倉量'])
    df = df.loc[(df['賣權未平倉量'] >= 0) & (df['買權未平倉量'] > 0)].copy()
    df['P/C未平倉比率(%)'] = (df['賣權未平倉量'] / df['買權未平倉量'] * 100).round(2)
    # 官網公布比率通常為小數點兩位；顯著不一致時保留計算值並警告。
    mismatch = df['官網P/C(%)'].notna() & (df['官網P/C(%)'] - df['P/C未平倉比率(%)']).abs().gt(.025)
    if mismatch.any():
        print(f'  ⚠️ P/C 口數重算與官網差異超過 0.025%：{int(mismatch.sum())} 日；使用口數重算')
    return df[PC_COLUMNS].sort_values('日期').drop_duplicates('日期', keep='last')


def fetch_pc_ratio_chunk(begin, end):
    """官方端點分批下載，避免超過網站單次期間限制。"""
    cache_file = CACHE / f'pc_{begin:%Y%m%d}_{end:%Y%m%d}.pkl'
    if cache_file.exists() and end < TODAY:
        return pd.read_pickle(cache_file)
    payload = {'queryStartDate': begin.strftime('%Y/%m/%d'),
               'queryEndDate': end.strftime('%Y/%m/%d')}
    try:
        resp = session.post(URL_PC, data=payload, timeout=50)
        resp.raise_for_status()
        df = parse_pc_ratio_csv(resp.content)
        df = df.loc[df['日期'].between(begin, end)].reset_index(drop=True)
        if not df.empty and end < TODAY:
            df.to_pickle(cache_file)
        return df
    except Exception as err:
        print(f'  ⚠️ P/C {begin:%Y/%m/%d}～{end:%Y/%m/%d} 下載失敗：{str(err)[:150]}')
        return pd.DataFrame(columns=PC_COLUMNS)


def fetch_pc_ratio_history():
    """依時間連續分成 28 天一批；未成功的日期不補值。"""
    chunks = []
    # Align to fixed 28-day boundaries so a daily run reuses old cache files.
    epoch = pd.Timestamp('2000-01-01')
    begin = START.normalize() - pd.Timedelta(days=(START.normalize()-epoch).days % 28)
    index = 0
    total = ((TODAY - begin).days // 28) + 1
    while begin <= TODAY:
        end = min(begin + pd.Timedelta(days=27), TODAY)
        index += 1
        df = fetch_pc_ratio_chunk(begin, end)
        if not df.empty:
            chunks.append(df)
        print(f'  P/C [{index:02d}/{total:02d}] {begin:%Y/%m/%d}～{end:%Y/%m/%d}：{len(df)} 個交易日')
        begin = end + pd.Timedelta(days=1)
        time.sleep(.22)
    if not chunks:
        return pd.DataFrame(columns=PC_COLUMNS)
    merged = (pd.concat(chunks, ignore_index=True).sort_values('日期')
              .drop_duplicates('日期', keep='last'))
    return merged.loc[merged['日期'].between(START, TODAY)].reset_index(drop=True)


def build_pc_figure(df):
    """雙線圖：左軸 P/C 未平倉量比率 (%)，右軸臺灣加權指數 (點)。"""
    fig = go.Figure()
    for label, col, color, axis, suffix in [
        ('P/C 未平倉比率', 'P/C未平倉比率(%)', PC_COLORS[0], 'y', '%'),
        ('加權指數', '加權指數', PC_COLORS[1], 'y2', '點'),
    ]:
        fig.add_trace(go.Scatter(
            x=df['日期'], y=df[col], mode='lines', name=label, yaxis=axis,
            connectgaps=False, line=dict(color=color, width=2.3),
            hovertemplate='%{x|%Y-%m-%d}<br>' + label + ': %{y:,.2f} ' + suffix + '<extra></extra>',
        ))
    fig.update_layout(
        template='plotly_white', width=1350, height=710,
        title=dict(text='TXO P/C 未平倉比率 vs 加權指數｜近三年',
                   x=0.02, y=0.98, xanchor='left', yanchor='top', font=dict(size=22)),
        font=dict(family='Noto Sans CJK TC, Microsoft JhengHei, Arial', size=12),
        showlegend=True,
        legend=dict(orientation='h', x=.02, y=1.16, xanchor='left', yanchor='top'),
        margin=dict(l=83, r=93, t=175, b=105),
        xaxis=dict(title='日期（左：三年前；右：今日）', range=[START, TODAY],
                   rangeselector=dict(buttons=[
                       dict(count=3, label='3個月', step='month', stepmode='backward'),
                       dict(count=1, label='1年', step='year', stepmode='backward'),
                       dict(count=3, label='3年', step='year', stepmode='backward'),
                       dict(step='all', label='全部'),
                   ]), rangeslider=dict(visible=True, thickness=.07)),
        yaxis=dict(title='P/C 未平倉量比率 (%)', ticksuffix='%', zeroline=False),
        yaxis2=dict(title='加權指數（點）', overlaying='y', side='right', showgrid=False),
        hovermode='x unified',
    )
    # 參考門檻，不計入兩條主線；只有歷史比較用途，非買賣訊號。
    fig.add_hline(y=60, line_color='#BF5C6D', line_dash='dot', opacity=.62)
    fig.add_hline(y=100, line_color='#95A1B5', line_dash='dash', opacity=.45)
    return fig


def prepare_data(long_df, index_df, option_kind='Put'):
    """每位法人、每個權別分開計算：Put SP－BP；Call SC－BC。"""
    if option_kind not in ('Put', 'Call'):
        raise ValueError('option_kind 必須是 Put 或 Call')
    b, s = ('BP', 'SP') if option_kind == 'Put' else ('BC', 'SC')
    selected = long_df.loc[long_df['權別'].eq(option_kind)].copy() if not long_df.empty else empty_txo()
    result = {}
    for who in INSTITUTIONS:
        inst = selected.loc[selected['身份別'].eq(who),
                            ['日期', '買方未平倉金額(億元)', '賣方未平倉金額(億元)']].copy()
        inst = inst.rename(columns={
            '買方未平倉金額(億元)': f'{who}{b}金額(億元)',
            '賣方未平倉金額(億元)': f'{who}{s}金額(億元)',
        })
        inst[f'{who}{s}－{b}(億元)'] = inst[f'{who}{s}金額(億元)'] - inst[f'{who}{b}金額(億元)']
        inst['日期'] = pd.to_datetime(inst['日期'])
        joined = pd.merge(index_df, inst, on='日期', how='outer').sort_values('日期')
        joined = joined.loc[joined['日期'].between(START, TODAY)].reset_index(drop=True)
        result[who] = joined[['日期', f'{who}{b}金額(億元)', f'{who}{s}金額(億元)',
                               f'{who}{s}－{b}(億元)', '加權指數']]
    master = None
    for who, df in result.items():
        part = df.drop(columns='加權指數')
        master = part if master is None else pd.merge(master, part, on='日期', how='outer')
    master = pd.merge(master, index_df, on='日期', how='outer').sort_values('日期')
    master = master.loc[master['日期'].between(START, TODAY)].reset_index(drop=True)
    return result, master


def build_figure(who, df, option_kind='Put'):
    b, s = ('BP', 'SP') if option_kind == 'Put' else ('BC', 'SC')
    cn = '賣權 Put' if option_kind == 'Put' else '買權 Call'
    fig = go.Figure()
    series = [
        (f'{who} {b}', f'{who}{b}金額(億元)', CHART_COLORS[0], 'y'),
        (f'{who} {s}', f'{who}{s}金額(億元)', CHART_COLORS[1], 'y'),
        (f'{s}－{b}', f'{who}{s}－{b}(億元)', CHART_COLORS[2], 'y'),
        ('加權指數', '加權指數', CHART_COLORS[3], 'y2'),
    ]
    for label, col, color, axis in series:
        fig.add_trace(go.Scatter(
            x=df['日期'], y=df[col], name=label, mode='lines',
            yaxis=axis, connectgaps=False, line=dict(color=color, width=2.0),
            hovertemplate='%{x|%Y-%m-%d}<br>' + label + ': %{y:,.2f}' +
                          (' 點<extra></extra>' if axis == 'y2' else ' 億元<extra></extra>'),
        ))
    fig.update_layout(
        template='plotly_white', width=1350, height=710,
        title=dict(text=f'{who}｜TXO {cn} {b}／{s} 未平倉金額＋加權指數｜近三年',
                   x=.02, y=.98, xanchor='left', yanchor='top', font=dict(size=22)),
        font=dict(family='Noto Sans CJK TC, Microsoft JhengHei, Arial', size=12),
        showlegend=True,
        legend=dict(orientation='h', x=.02, y=1.16, xanchor='left', yanchor='top'),
        margin=dict(l=83, r=93, t=175, b=105),
        xaxis=dict(title='日期（左：三年前；右：今日）', range=[START, TODAY],
                   rangeselector=dict(buttons=[
                       dict(count=3, label='3個月', step='month', stepmode='backward'),
                       dict(count=1, label='1年', step='year', stepmode='backward'),
                       dict(count=3, label='3年', step='year', stepmode='backward'),
                       dict(step='all', label='全部'),
                   ]), rangeslider=dict(visible=True, thickness=.07)),
        yaxis=dict(title=f'{who} {cn} 未平倉契約金額（億元）', zeroline=False),
        yaxis2=dict(title='加權指數（點）', overlaying='y', side='right', showgrid=False),
        hovermode='x unified',
    )
    fig.add_hline(y=0, line_color='#9aa4b0', line_dash='dash', opacity=.5)
    return fig


def plot_payload(fig):
    """HTML 使用乾淨的 Plotly JSON，不繼承 widget 標題、圖例與日期選單。"""
    obj = fig.to_plotly_json()
    layout = dict(obj['layout'])
    # 明確刪除：不是 update_layout(title=None)，避免任何圖表標題殘留。
    for key in ('title', 'legend', 'width', 'rangeselector', 'updatemenus'):
        layout.pop(key, None)
    layout.update(showlegend=False, autosize=True, height=550,
                  margin=dict(l=78, r=90, t=20, b=75))
    xaxis = dict(layout.get('xaxis', {}))
    xaxis.pop('rangeselector', None)
    xaxis.pop('rangeslider', None)
    xaxis['title'] = {'text': '日期'}
    layout['xaxis'] = xaxis
    series = []
    for original in obj['data']:
        tr = dict(original)
        tr['showlegend'] = False
        series.append(tr)
    return {'data': series, 'layout': layout}


CSS = r'''
:root{color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#eff3f8;color:#202d42;font-family:"Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif}
.page{width:min(1510px,calc(100% - 32px));margin:24px auto 55px}
.top{display:block;padding:23px 26px;background:#fff;border:1px solid #d8e1ed;border-radius:12px;margin-bottom:24px}
.top h1{display:block;font-size:clamp(21px,2.25vw,30px);margin:0 0 10px;line-height:1.42}
.top p{font-size:13px;line-height:1.7;color:#5a6b80;margin:0}
.jump{display:flex;flex-wrap:wrap;gap:10px;margin-top:15px}
.jump a{text-decoration:none;color:#1b5ab8;background:#edf3ff;border:1px solid #d5e4fc;padding:7px 13px;border-radius:7px;font-size:13px}
.card{display:block;position:relative;background:#fff;border:1px solid #d8e1ed;border-radius:13px;margin-bottom:27px;overflow:hidden}
/* 標題、圖例、日期切換各自佔一排：不使用浮動或 Plotly 的 paper 座標 */
.card-header{display:block;position:relative;padding:22px 26px 19px;background:#fff;border-bottom:1px solid #e6ecf4}
.card-header h2{display:block;position:static;font-size:clamp(19px,2vw,24px);margin:0 0 7px;line-height:1.5}
.card-header p{display:block;font-size:13px;margin:0;line-height:1.65;color:#617187}
.legendbar{display:block;position:static;padding:17px 25px 14px;background:#f9fbff;border-bottom:1px solid #e5eaf2}
.legend{display:flex;flex-wrap:wrap;align-items:center;gap:10px 12px;min-height:31px}
.rangebar{display:block;padding:13px 25px;background:#fff;border-bottom:1px solid #edf1f5}
.ranges{display:flex;flex-wrap:wrap;gap:9px;align-items:center;min-height:30px}
.legend-btn,.range-btn{cursor:pointer;display:inline-flex;align-items:center;gap:9px;white-space:nowrap;padding:9px 13px;border:1px solid #d6dfeb;background:#fff;color:#253a56;border-radius:8px;font:inherit;font-size:13px;line-height:1.15}
.legend-btn[aria-pressed="false"]{opacity:.42}
.range-btn.active{background:#dfeeff;border-color:#92b7ef;color:#154a9c}
.legend-line{display:inline-block;width:28px;height:4px;flex:none;border-radius:3px}
.chart-area{display:block;position:relative;clear:both;isolation:isolate;padding:14px 9px 0;height:580px;min-height:580px;background:#fff}
.chart-host{display:block;position:relative;width:100%;height:550px;min-width:0}
.foot{font-size:12px;color:#667085;padding:0 25px 23px;line-height:1.8}
.version{display:inline-block;margin-left:7px;color:#1762a7;font-size:12px;background:#e5f0ff;border-radius:6px;padding:4px 7px;vertical-align:middle}
@media(max-width:700px){.page{width:calc(100% - 12px);margin:6px auto}.top{padding:18px 14px}.card-header{padding:18px 14px}.legendbar,.rangebar{padding:13px}.legend-btn,.range-btn{font-size:12px;padding:9px 11px}.chart-area{padding:12px 0 0;height:570px;min-height:570px}.foot{padding:0 14px 15px}}
'''

JS = r'''
// Plotly 僅渲染線圖（法人 4 條，P/C 2 條）；標題、圖例、選單均在圖表外。
(async function(){
  const cards = [...document.querySelectorAll('.card')];
  for (const card of cards){
    const suffix = card.dataset.suffix;
    const host = document.getElementById('plot-' + suffix);
    const spec = JSON.parse(document.getElementById('spec-' + suffix).textContent);
    await Plotly.newPlot(host, spec.data, spec.layout, {responsive:true,displaylogo:false,scrollZoom:true});
    card.querySelectorAll('.legend-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const i = Number(btn.dataset.trace);
        const next = btn.getAttribute('aria-pressed') !== 'true';
        Plotly.restyle(host,{visible:next?true:'legendonly'},[i]);
        btn.setAttribute('aria-pressed',String(next));
      });
    });
    card.querySelectorAll('.range-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const fullStart = new Date(card.dataset.start+'T12:00:00');
        const end = new Date(card.dataset.end+'T12:00:00');
        const begin = new Date(end.getTime());
        const mode = btn.dataset.range;
        if(mode==='3m') begin.setMonth(begin.getMonth()-3);
        else if(mode==='1y') begin.setFullYear(begin.getFullYear()-1);
        else if(mode==='3y') begin.setFullYear(begin.getFullYear()-3);
        else begin.setTime(fullStart.getTime());
        if(begin < fullStart) begin.setTime(fullStart.getTime());
        const fmt = x => x.getFullYear()+'-'+String(x.getMonth()+1).padStart(2,'0')+'-'+String(x.getDate()).padStart(2,'0');
        Plotly.relayout(host,{'xaxis.range':[fmt(begin), card.dataset.end]});
        card.querySelectorAll('.range-btn').forEach(b=>b.classList.remove('active'));
        btn.classList.add('active');
      });
    });
  }
})();
'''



def html_card(key, fig, suffix):
    """標題、圖例與日期切換置於 Plotly 外層，避免重疊。"""
    spec = json.dumps(plot_payload(fig), ensure_ascii=False, cls=PlotlyJSONEncoder).replace('</', '<\\/')
    if key == PC_NAME:
        title = 'TXO P/C 未平倉比率 vs 加權指數'
        desc = '近三年｜P/C：Put OI ÷ Call OI × 100%（左軸）｜加權指數：點（右軸）'
        footer = '資料：期交所 pcRatioDown、證交所 FMTQIK。虛線 60%／100% 僅供參考；缺值不補 0。'
        traces = [('P/C 未平倉比率', PC_COLORS[0]), ('加權指數', PC_COLORS[1])]
    else:
        who, kind = key.split('｜', 1)
        b, s = ('BP', 'SP') if kind == 'Put' else ('BC', 'SC')
        cn = '賣權 Put' if kind == 'Put' else '買權 Call'
        title = f'{who}｜TXO {cn} {b}／{s} vs 加權指數'
        desc = f'近三年｜{b}、{s}、{s}－{b}：億元（左軸）｜加權指數：點（右軸）'
        footer = '來源：期交所選擇權買賣權分計（未平倉餘額契約金額）；證交所加權指數。缺漏不補 0。'
        traces = list(zip((f'{who} {b}', f'{who} {s}', f'{s}－{b}', '加權指數'), CHART_COLORS))
    legend = ''.join(
        f'<button class="legend-btn" type="button" data-trace="{i}" aria-pressed="true">'
        f'<span class="legend-line" style="background:{color}"></span>{esc(label)}</button>'
        for i, (label, color) in enumerate(traces))
    ranges = ''.join(f'<button type="button" class="range-btn{(" active" if name=="all" else "")}" '
                     f'data-range="{name}">{label}</button>'
                     for name, label in [('3m', '3個月'), ('1y', '1年'), ('3y', '3年'), ('all', '全部')])
    return f'''<article class="card" id="section-{suffix}" data-suffix="{suffix}" data-start="{START:%Y-%m-%d}" data-end="{TODAY:%Y-%m-%d}">
      <header class="card-header"><h2>{esc(title)} <span class="version">V13</span></h2>
      <p>{esc(desc)}</p></header>
      <div class="legendbar"><nav class="legend" aria-label="{esc(key)}曲線開關">{legend}</nav></div>
      <div class="rangebar"><nav class="ranges" aria-label="日期範圍">{ranges}</nav></div>
      <div class="chart-area"><div class="chart-host" id="plot-{suffix}"></div></div>
      <div class="foot">{esc(footer)}</div>
      <script type="application/json" id="spec-{suffix}">{spec}</script>
    </article>'''


def write_html(path, figs, title, combined=False):
    """內嵌 Plotly.js 的離線 HTML，可互動縮放、曲線開關、日期範圍切換。"""
    section_ids = {f'{who}｜{kind}': f'{slug}_{kind.lower()}'
                   for who, slug in [('外資', 'foreign'), ('投信', 'trust'), ('自營商', 'dealer')]
                   for kind in ('Put', 'Call')}
    section_ids[PC_NAME] = 'pc'
    sections = '\n'.join(html_card(who, figs[who], section_ids[who]) for who in figs)
    nav = ('<nav class="jump">' + ''.join(
        f'<a href="#section-{section_ids[who]}">{esc(who)}</a>' for who in figs
    ) + '</nav>') if combined else ''
    doc = f'''<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
 <meta name="viewport" content="width=device-width,initial-scale=1"><title>V13｜{esc(title)}</title>
 <style>{CSS}</style><script src="plotly.min.js"></script></head><body><main class="page">
 <header class="top"><h1>{esc(title)} <span class="version">V13 BC/SC + BP/SP</span></h1>
 <p>期間：{START:%Y/%m/%d} ～ {TODAY:%Y/%m/%d}（台灣時間）｜未平倉金額以億元呈現，缺值不補零。</p>
 {nav}</header>{sections}</main><script>{JS}</script></body></html>'''
    Path(path).write_text(doc, encoding='utf-8')


def export_excel(put_by_inst, call_by_inst, master, pc_df, path):
    with pd.ExcelWriter(path, engine='xlsxwriter', datetime_format='yyyy-mm-dd') as writer:
        sheets = {'三大法人整合': master, 'P_C未平倉比率': pc_df}
        for who in INSTITUTIONS:
            sheets[f'{who}_BP_SP'] = put_by_inst[who]
            sheets[f'{who}_BC_SC'] = call_by_inst[who]
        for sheetname, df in sheets.items():
            df.to_excel(writer, sheet_name=sheetname, index=False)
            ws = writer.sheets[sheetname]
            ws.freeze_panes(1, 1)
            ws.autofilter(0, 0, len(df), len(df.columns) - 1)
            ws.set_column(0, 0, 15)
            ws.set_column(1, len(df.columns) - 1, 22,
                          writer.book.add_format({'num_format': '#,##0.00;[Red](#,##0.00)'}))
            ws.set_row(0, 25, writer.book.add_format({'bold': True, 'bg_color': '#E8F0FE'}))


def build_tw_report(report, exported):
    print(f'期間：{START:%Y/%m/%d} ～ {TODAY:%Y/%m/%d}（近三年）')
    print('標的：TXO 臺指選擇權｜外資、投信、自營商｜Put BP/SP + Call BC/SC')
    print('BP/SP＝賣權買方/賣方未平倉金額；BC/SC＝買權買方/賣方未平倉金額')
    print('兩組均繪製賣方減買方，單位億元；搭配證交所加權指數')
    months = pd.period_range(START.to_period('M'), TODAY.to_period('M'), freq='M')
    all_options, all_indices = [], []
    print(f'\n[1/4] 期交所 TXO Put + Call 共用 {len(months)} 個月份的來源')
    for i, month in enumerate(months, 1):
        frame = fetch_option_month(month)
        if not frame.empty:
            all_options.append(frame)
        puts = int(frame['權別'].eq('Put').sum()) if not frame.empty else 0
        calls = int(frame['權別'].eq('Call').sum()) if not frame.empty else 0
        print(f'  [{i:02d}/{len(months):02d}] {month}：Put {puts} 列、Call {calls} 列')
        time.sleep(.25)
    print(f'\n[2/4] 證交所加權指數：{len(months)} 個月份')
    for i, month in enumerate(months, 1):
        frame = fetch_twii_month(month)
        if not frame.empty:
            all_indices.append(frame)
        if i % 6 == 0 or i == len(months):
            print(f'  [{i:02d}/{len(months):02d}] 已完成')
        time.sleep(.30)
    options = (pd.concat(all_options, ignore_index=True)
               .drop_duplicates(['日期', '權別', '身份別'], keep='last')
               if all_options else empty_txo())
    indices = (pd.concat(all_indices, ignore_index=True).sort_values('日期')
               .drop_duplicates('日期', keep='last')
               if all_indices else pd.DataFrame(columns=['日期', '加權指數']))
    print('\n[3/4] 期交所 TXO Put/Call 未平倉量比率：28 天分批')
    pc_raw = fetch_pc_ratio_history()
    for frame in (options, indices, pc_raw):
        frame['日期'] = pd.to_datetime(frame['日期'])
    options = backfill_txo_from_pc(options, pc_raw, indices)
    put_data, put_master = prepare_data(options, indices, 'Put')
    call_data, call_master = prepare_data(options, indices, 'Call')
    pc_df = pd.merge(pc_raw, indices, on='日期', how='outer').sort_values('日期')
    pc_df = pc_df.loc[pc_df['日期'].between(START, TODAY)].reset_index(drop=True)
    # 合併共用指數後，再加入 Put/Call OI 比率，避免加權指數重複欄位。
    master = pd.merge(put_master.drop(columns='加權指數'),
                      call_master.drop(columns='加權指數'), on='日期', how='outer')
    master = pd.merge(master, indices, on='日期', how='outer')
    master = pd.merge(master, pc_raw, on='日期', how='outer').sort_values('日期')
    master = master.loc[master['日期'].between(START, TODAY)].reset_index(drop=True)
    print('\n法人資料筆數（非空白的未平倉金額）：')
    for who in INSTITUTIONS:
        for kind, data, s, b in [('Put', put_data, 'SP', 'BP'), ('Call', call_data, 'SC', 'BC')]:
            count = int(data[who][f'{who}{s}－{b}(億元)'].notna().sum())
            print(f'  {who} {kind} {b}/{s}: {count} 日' + ('（⚠️ 缺資料）' if not count else ''))
    print(f'  加權指數：{int(master["加權指數"].notna().sum())} 日')
    print(f'  P/C 比率：{int(pc_df["P/C未平倉比率(%)"].notna().sum())} 日')
    if options.empty and indices.empty and pc_raw.empty:
        print('⚠️ 所有台灣來源皆無資料；台灣曲線保留空值，仍嘗試美股。')

    report = Path(report)
    report.mkdir(parents=True, exist_ok=True)
    if TAIFEX_DIAGNOSTICS:
        diagnostic = report / '期交所下載診斷_V13.txt'
        diagnostic.write_text('\n'.join(f'{a:%Y-%m-%d}～{b:%Y-%m-%d}: {why}'
                                         for a, b, why in TAIFEX_DIAGNOSTICS), encoding='utf-8')
        exported.append(diagnostic)
    print('\n[4/4] 建立台灣七張 Plotly 圖、互動 HTML、CSV、XLSX...')
    figs = {}
    for kind, data, b, s in [('Put', put_data, 'BP', 'SP'), ('Call', call_data, 'BC', 'SC')]:
        for who in INSTITUTIONS:
            key = f'{who}｜{kind}'
            fig = build_figure(who, data[who], kind)
            figs[key] = fig
            filename = f'{who}_TXO_{b}_{s}_加權_近三年'
            csv = report / f'{filename}.csv'
            data[who].to_csv(csv, index=False, encoding='utf-8-sig', date_format='%Y-%m-%d')
            exported.append(csv)
            html_path = report / f'{filename}.html'
            write_html(html_path, {key: fig}, f'{who}｜TXO {kind} {b}／{s} × 加權指數｜近三年')
            exported.append(html_path)
    figs[PC_NAME] = build_pc_figure(pc_df)
    pc_csv = report / 'TXO_P_C未平倉比率_加權指數_近三年.csv'
    pc_df.to_csv(pc_csv, index=False, encoding='utf-8-sig', date_format='%Y-%m-%d')
    exported.append(pc_csv)
    pc_html = report / 'TXO_P_C未平倉比率_加權指數_近三年.html'
    write_html(pc_html, {PC_NAME: figs[PC_NAME]}, 'TXO P/C 未平倉比率 × 加權指數｜近三年')
    exported.append(pc_html)
    all_raw = report / 'TXO_期交所Put_Call_三大法人原始整理_近三年.csv'
    options.to_csv(all_raw, index=False, encoding='utf-8-sig', date_format='%Y-%m-%d')
    exported.append(all_raw)
    merged_csv = report / '三大法人_BC_SC_BP_SP_及P_C整合_近三年.csv'
    master.to_csv(merged_csv, index=False, encoding='utf-8-sig', date_format='%Y-%m-%d')
    exported.append(merged_csv)
    xlsx = report / '三大法人_BC_SC_BP_SP_P_C_加權_近三年.xlsx'
    export_excel(put_data, call_data, master, pc_df, xlsx)
    exported.append(xlsx)
    combined = report / '三大法人_BC_SC_BP_SP_及P_C_七圖總覽_V13.html'
    write_html(combined, figs, 'TXO 三大法人 Put BP／SP + Call BC／SC + P/C OI vs 加權指數｜近三年',
               combined=True)
    exported.append(combined)

    dfs = {f'{who}｜Put': put_data[who] for who in INSTITUTIONS}
    dfs.update({f'{who}｜Call': call_data[who] for who in INSTITUTIONS})
    dfs[PC_NAME] = pc_df
    return figs, dfs


# =====================================================================
# V22 | 美股 Put/Call Open Interest 歷史、78 組預設圖與自選股 Widget
# 來源：Half on a Double (https://halfonadouble.com/data)
# 僅使用 date/close/oi_puts/oi_calls/total_open_interest，非 Cboe 官方數據。
# SPX & SPXW 僅合併相同交易日的數據；SMH/XLK 為指數代理。
# 來源若不存在或失效，顯示失敗，不以成交量、假 0 補齊。
# =====================================================================

US_ONLY = False   # True：只執行美股七十八張圖
US_RATIO_COL = 'P/C未平倉比率(%)'
HALF_BASE = 'https://halfonadouble.com/api/v1/history'
HALF_SITE = 'https://halfonadouble.com/data'
HIST_CACHE = OUT / 'half_on_a_double_cache_v10'
HIST_CACHE.mkdir(parents=True, exist_ok=True)
US_META = {
 'S&P 500（SPX＋SPXW）': dict(roots=('SPX','SPXW'), key='sp500', price='S&P 500 指數', note='SPX＋SPXW：同一日分別加總 Put 與 Call OI'),
 'Nasdaq 100（NDX）': dict(roots=('NDX',), key='nasdaq100', price='Nasdaq 100 指數', note='NDX 選擇權，不是 QQQ ETF'),
 '費半（SMH ETF 代理）': dict(roots=('SMH',), key='semiconductor', price='SMH ETF', note='SMH 選擇權；不是 SOX 指數選擇權'),
 'S&P Technology（XLK ETF 代理）': dict(roots=('XLK',), key='technology', price='XLK ETF', note='XLK 選擇權；不是科技指數選擇權'),
 'SOXX（半導體 ETF）': dict(roots=('SOXX',), key='soxx', price='SOXX ETF', note='SOXX ETF 本身的選擇權未平倉量；不是 SOX 指數'),
 'IGV（軟體 ETF）': dict(roots=('IGV',), key='igv', price='IGV ETF', note='IGV ETF 本身的選擇權未平倉量'),
}

# ================= V22: OCC Series Search + monthly market aggregate =================
OCC_URL = 'https://marketdata.theocc.com/series-search'
OCC_MARKET_URL = 'https://marketdata.theocc.com/daily-open-interest'
OCC_SITE = 'https://www.theocc.com/market-data/market-data-reports/series-and-trading-data/series-search'
OCC_MONTHS = 24
OCC_MARKET_HISTORY = True  # 三張市場整體歷史圖
OCC_TEST_MONTHS = 0  # 0=近24個月；1=只測當月
OCC_LOCAL_CACHE = OUT / 'occ_series_market_v15'
OCC_STATUS = []
OCC_META = {
    'TSM（台積電 ADR）': dict(roots=('TSM',), key='occ_tsm', price='TSM ADR', ticker='TSM'),
    'EWT（台灣 ETF）': dict(roots=('EWT',), key='occ_ewt', price='EWT ETF', ticker='EWT'),
    'XSD（半導體 ETF）': dict(roots=('XSD',), key='occ_xsd', price='XSD ETF', ticker='XSD'),
    'VIX＋VIXW（恐慌指數）': dict(roots=('VIX','VIXW'), key='occ_vix', price='VIX 指數', ticker='^VIX'),
    'QQQ（Nasdaq 100 ETF）': dict(roots=('QQQ',), key='occ_qqq', price='QQQ ETF', ticker='QQQ'),
    'VOO（S&P 500 ETF）': dict(roots=('VOO',), key='occ_voo', price='VOO ETF', ticker='VOO'),
}
# 保留 V17 八檔個股：Half 歷史優先，OCC 最新快照獨立保留。
# APPL 是 AAPL 的常見誤植；GOOG 為 Class C，不混入 GOOGL Class A。
NEW_STOCKS = {
    'LSCC': 'Lattice Semiconductor', 'NVDA': 'NVIDIA',
    'GOOG': 'Alphabet Class C', 'MSFT': 'Microsoft', 'META': 'Meta Platforms',
    'TSLA': 'Tesla', 'AMZN': 'Amazon', 'AAPL': 'Apple',
}
for _symbol, _company in NEW_STOCKS.items():
    OCC_META[f'{_symbol}（{_company}）'] = dict(
        roots=(_symbol,), key='occ_'+_symbol.lower(), price=_symbol+' 股價', ticker=_symbol)

# V18 新增七組，按使用者指定的 ticker 原樣查詢。
# 不將 BAI 改為 BBAI，也不猜測 DISK、LAZR 等是否存在或已更名。
# Half 歷史與 OCC 快照分開；若來源沒有該根代碼，保留缺值及錯誤資訊。
V18_NEW_SYMBOLS = ('IWM', 'BAI', 'MAGS', 'DISK', 'DRAM', 'LAZR', 'LYTE')
for _symbol in V18_NEW_SYMBOLS:
    OCC_META[_symbol] = dict(
        roots=(_symbol,), key='occ_'+_symbol.lower(), price=_symbol+' 價格', ticker=_symbol)

# V19 新增九組；BRK.B 顯示原代號，標準選擇權根代碼 BRKB，Yahoo BRK-B。
# ANT 與 SPCX 按使用者指定代碼查詢，不擅自改為其他公司或 ETF。
V19_NEW_SYMBOLS = {
    'DIA': ('DIA', 'DIA', 'DIA ETF'),
    'BRK.B': ('BRKB', 'BRK-B', 'Berkshire Hathaway Class B'),
    'ANT': ('ANT', 'ANT', 'ANT'),
    'AMD': ('AMD', 'AMD', 'AMD'),
    'SPCX': ('SPCX', 'SPCX', 'SPCX'),
    'MRVL': ('MRVL', 'MRVL', 'Marvell Technology'),
    'AVGO': ('AVGO', 'AVGO', 'Broadcom'),
    'INTC': ('INTC', 'INTC', 'Intel'),
    'MU': ('MU', 'MU', 'Micron Technology'),
}
for _symbol, (_root, _ticker, _label) in V19_NEW_SYMBOLS.items():
    OCC_META[_symbol] = dict(roots=(_root,), key='occ_'+_root.lower(),
                            price=_label+' 價格', ticker=_ticker)

# V20 新增十七組，三個資料來源均採指定原始代碼。
# SKHY 不自動替換成 SKYH 或其他代碼；若來源無資料，保留缺值及診斷。
V20_NEW_SYMBOLS = (
    'CRDO', 'BE', 'QCOM', 'DELL', 'LITE', 'COHR', 'GLW', 'NOK', 'SNDK',
    'STX', 'WDC', 'SKHY', 'VRT', 'NBIS', 'ORCL', 'CRWV', 'IREN',
)
for _symbol in V20_NEW_SYMBOLS:
    OCC_META[_symbol] = dict(
        roots=(_symbol,), key='occ_'+_symbol.lower(), price=_symbol+' 價格', ticker=_symbol)

# V21 新增九檔 ETF，Half 歷史、OCC 快照及 Yahoo 股價均採指定代碼。
# 延續原本分開的 OI 資料口徑；沒有有效資料時保留缺值。
V21_NEW_SYMBOLS = ('XSW', 'XLE', 'XLF', 'XLI', 'XLP', 'XLV', 'XLY', 'XOP', 'ARTY')
for _symbol in V21_NEW_SYMBOLS:
    OCC_META[_symbol] = dict(
        roots=(_symbol,), key='occ_'+_symbol.lower(), price=_symbol+' ETF 價格', ticker=_symbol)

# V22 新增一檔 ETF 與六檔個股；依使用者指定代碼查詢，不自動替換。
V22_NEW_SYMBOLS = {
    'IDGT': 'IDGT ETF',
    'ALAB': 'ALAB',
    'PANW': 'PANW',
    'NET': 'NET',
    'CRWD': 'CRWD',
    'ZS': 'ZS',
    'OKTA': 'OKTA',
}
for _symbol, _label in V22_NEW_SYMBOLS.items():
    OCC_META[_symbol] = dict(
        roots=(_symbol,), key='occ_'+_symbol.lower(), price=_label+' 價格', ticker=_symbol)


# ETF 擴充：XLV 已有 Half + OCC；XLK 已有獨立科技 ETF 歷史圖。
# 保留 XLK 原圖表名稱及 key，補上 OCC 快照，避免重複圖表或遺失收藏。
# 新增六檔 ETF，三個來源使用完整原始代碼；缺值不補零、不猜測替代標的。
ETF_EXTENSION = {
    'XLU': 'XLU（公用事業 ETF）',
    'CIBR': 'CIBR（資安 ETF）',
    'HACK': 'HACK（資安 ETF）',
    'BUG': 'BUG（資安 ETF）',
    'XLC': 'XLC（通訊服務 ETF）',
    'XLB': 'XLB（原物料 ETF）',
}
for _symbol, _name in ETF_EXTENSION.items():
    OCC_META[_name] = dict(
        roots=(_symbol,), key='occ_'+_symbol.lower(), price=_symbol+' ETF 價格', ticker=_symbol)

for _name, _cfg in US_META.items():
    if _cfg['roots'] == ('XLK',):
        OCC_META[_name] = dict(_cfg, ticker='XLK')
        break


# 同一證券的資料商命名差異：依序查詢，僅採一個有效歷史序列，不合併。
HALF_SYMBOL_ALIASES = {'BRKB': ('BRKB', 'BRK.B', 'BRK-B')}
OCC_QUERY_ALIASES = {'BRKB': ('BRKB', 'BRK.B', 'BRK B', 'BRK/B', 'BRK-B')}
WIDGET_SYMBOL_ALIASES = {'APPL': 'AAPL', 'BRK.B': 'BRKB', 'BRK-B': 'BRKB'}

OCC_CATEGORY_NOTES = {
    'EQUITY': '股票類選擇權，包括個股及此報表歸入 Equity 的 ETF 選擇權；不是只有個股。',
    'INDEX': '指數及其他類選擇權，例如 SPX、NDX、VIX；不是指數 ETF 本身的選擇權。',
    'TOTAL': '全部選擇權：Equity＋Index/Other＋Debt 的 Put 與 Call 各自加總後再相除；不包含報表 Futures 欄。',
}
OCC_EXPLAIN = ('OCC Equity：股票類（含該報表分類下的 ETF）；OCC Index/Other：指數及其他；'
               'OCC Total Options：Equity＋Index/Other＋Debt，不含 Futures。'
               '各比率為 Put OI ÷ Call OI × 100%，不是三類比率的平均。'
               '市場 OI 不區分買方／賣方、法人／散戶，不能單憑 P/C 判斷多空。')

for _cfg in OCC_META.values():
    _cfg.update(provider='OCC', kind='snapshot', note='Series Search 最新結算快照；橫軸為紐約擷取日期，非已確認 OI 結算日。標準根代碼；其他根代碼另列。價格為擷取日期之前最近可得收盤，非同步報價。')
if OCC_MARKET_HISTORY:
    for _label, _root, _key in [('Equity 股票類','EQUITY','equity'),('Index/Other 指數及其他','INDEX','index'),('Total Options 全部選擇權','TOTAL','total')]:
        OCC_META['OCC '+_label] = dict(roots=(_root,), key='occ_market_'+_key, price='S&P 500 指數', ticker='^GSPC', provider='OCC', kind='market', note='Daily Open Interest 月報表；右軸為 S&P 500 參考指數。'+OCC_CATEGORY_NOTES[_root])
US_META.update(OCC_META)
for _cfg in OCC_META.values():
    if _cfg['kind']=='snapshot':
        _cfg.update(hybrid=True, note='Half on a Double 歷史與 OCC 標準根代碼快照分開顯示；OCC 圖點採推定前一美股交易日（未經 OCC 個別商品日期確認），保留原擷取日期與 UTC；無法推定時僅畫在擷取日。')
        if _cfg['roots']==('XLK',):
            _cfg['note'] += ' XLK 是科技 ETF 本身的選擇權，不是科技指數選擇權。'
        if _cfg['roots']==('SKHY',):
            _cfg['note'] += ' SKHY 按指定代碼原樣查詢，未自動替換為其他證券。'
        if _cfg['roots']==('BRKB',):
            _cfg['note'] += ' BRK.B：Half 嘗試 BRKB／BRK.B／BRK-B，OCC 根代碼 BRKB，Yahoo BRK-B；不混入 BRK.A。'
        if _cfg['roots']==('VIX','VIXW'):
            _cfg['note'] += ' VIX 單獨完整歷史另畫；合計只取 VIX/VIXW 同日有值，不補零。'

OCC_FIELDS = ['日期','Put未平倉量','Call未平倉量','總未平倉量',US_RATIO_COL,'指數收盤','來源','實際根代碼','全部Put OI','全部Call OI','全部P/C(%)','全部根代碼','擷取時間UTC','價格日期']
OCC_RAW_FIELDS = ['日期','underlying','root','put','call','captured_utc','kind']
OCC_LINE = re.compile(r'^(\S+)\s+(\d{4})\s+(\d{1,2})\s+(\d{1,2})\s+(\d+)\s+(\d{3})\s+([CP](?:\s+[CP])?)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+|-)\s*$')


def occ_parse_series(data, symbol):
    text = data.decode('utf-8-sig') if isinstance(data,bytes) else data
    if not re.search(r'Series Search Results for\s+'+re.escape(symbol)+r'(?![A-Za-z0-9./-])', text, re.I):
        raise ValueError('Series Search 標題不符：'+repr(text[:150]))
    rows=[]; bad=[]
    for line in text.splitlines():
        m=OCC_LINE.fullmatch(line.strip())
        if not m:
            if re.match(r'^\s*\S+\s+\d{4}\s+\d{1,2}\s+\d{1,2}\s+',line): bad.append(line)
            continue
        root,y,mo,d,si,sd,cp,call,put,limit=m.groups()
        rows.append(dict(root=root, expiration=pd.Timestamp(year=int(y),month=int(mo),day=int(d)), strike=int(si)+int(sd)/1000, cp=cp, call=int(call.replace(',','')), put=int(put.replace(',',''))))
    if bad: raise ValueError(f'{len(bad)} 契約列格式不符；拒絕部分加總：'+repr(bad[0]))
    if not rows: raise ValueError('未解析到契約資料')
    return pd.DataFrame(rows).drop_duplicates()


def occ_parse_market(data, period):
    import csv
    text=data.decode('utf-8-sig') if isinstance(data,bytes) else data
    lines=list(csv.reader(io.StringIO(text)))
    if not lines or not lines[0] or 'Daily Open Interest' not in lines[0][0]: raise ValueError('非 Daily Open Interest 月報表')
    header=next((i for i,r in enumerate(lines) if r[:2]==['Date','Equity'] and 'Index/Other' in r and 'Futures' in r),None)
    if header is None or [s.strip() for s in lines[header+1][1:10]] != ['Calls','Puts','Total']*3: raise ValueError('月報表欄位不符')
    rows=[]
    for r in lines[header+2:]:
        if not r or not re.fullmatch(r'\d{1,2}/\d{1,2}/\d{4}',r[0].strip()): continue
        day=pd.to_datetime(r[0],format='%m/%d/%Y')
        if day.to_period('M')!=period: raise ValueError('月報表日期與要求月份不符')
        nums=[int(v.replace(',','').strip()) for v in r[1:12]]
        if len(nums)!=11 or min(nums)<0 or any(nums[i]+nums[i+1]!=nums[i+2] for i in (0,3,6)) or nums[2]+nums[5]+nums[8]+nums[9]!=nums[10]: raise ValueError('月報表加總驗證失敗')
        for root,call,put in [('EQUITY',nums[0],nums[1]),('INDEX',nums[3],nums[4]),('TOTAL',nums[0]+nums[3]+nums[6],nums[1]+nums[4]+nums[7])]:
            rows.append({'日期':day.strftime('%Y-%m-%d'),'underlying':'MARKET','root':root,'put':put,'call':call,'captured_utc':'','kind':'market'})
    if not rows: raise ValueError('月報表無有效日期')
    return pd.DataFrame(rows,columns=OCC_RAW_FIELDS)


def occ_cache_dir():
    path=OCC_LOCAL_CACHE
    path.mkdir(parents=True,exist_ok=True)
    return path


def occ_fetch_history():
    cache=occ_cache_dir(); OCC_STATUS.clear()
    for cfg in OCC_META.values():
        if cfg['kind']!='snapshot': continue
        symbol=cfg['roots'][0]
        try:
            errors=[]
            for query_symbol in OCC_QUERY_ALIASES.get(symbol,(symbol,)):
                try:
                    r=session.get(OCC_URL,params={'symbolType':'U','symbol':query_symbol},timeout=(15,60)); r.raise_for_status()
                    detail=occ_parse_series(r.content,query_symbol)
                    tab=detail.groupby('root',as_index=False)[['put','call']].sum()
                    missing=set(cfg['roots'])-set(tab.root)
                    if missing: raise ValueError('缺標準根代碼 '+str(missing))
                    break
                except Exception as exc:
                    errors.append(f'{query_symbol}: {exc}')
            else:
                raise ValueError('；'.join(errors))
            stamp=datetime.now(ZoneInfo('UTC')); day=stamp.astimezone(ZoneInfo('America/New_York')).strftime('%Y-%m-%d')
            tab=tab.assign(日期=day,underlying=symbol,captured_utc=stamp.isoformat(),kind='snapshot')[OCC_RAW_FIELDS]
            # 同一紐約擷取日保留最後一次完整快照；不回填任何歷史日期。
            p=cache/f'snapshot_{symbol}_{day}.csv'; tmp=p.with_suffix('.tmp'); tab.to_csv(tmp,index=False); tmp.replace(p)
            # Raw contract details are not archived; aggregated root snapshots persist.
            OCC_STATUS.append({'日期':day,'狀態':'HTTP '+str(r.status_code),'有效根代碼數':len(tab),'命中':query_symbol+' → '+','.join(tab.root),'錯誤':''})
            print(f'  ✅ OCC {symbol}（查詢 {query_symbol}）：{len(detail)} 列；擷取日 {day}；roots={list(tab.root)}')
        except Exception as exc:
            OCC_STATUS.append({'日期':TODAY,'狀態':'failed','命中':symbol,'錯誤':str(exc)})
            print(f'  ⚠️ OCC {symbol}: {exc}；保留舊快取')
        time.sleep(.3)
    if OCC_MARKET_HISTORY:
        ny_day=pd.Timestamp(datetime.now(ZoneInfo('America/New_York')).date())
        start=ny_day-pd.DateOffset(months=OCC_MONTHS-1)
        periods=list(pd.period_range(start,ny_day,freq='M'))[::-1]
        if OCC_TEST_MONTHS: periods=periods[:OCC_TEST_MONTHS]
        for period in periods:
            p=cache/f'market_{period}.csv'
            if p.exists() and period < ny_day.to_period('M')-1: continue
            try:
                date=min(period.end_time.normalize(),ny_day)
                r=session.get(OCC_MARKET_URL,params={'reportDate':date.strftime('%m/%d/%Y'),'action':'download','format':'csv'},timeout=(15,60)); r.raise_for_status()
                tab=occ_parse_market(r.content,period)
                tmp=p.with_suffix('.tmp'); tab.to_csv(tmp,index=False); tmp.replace(p)
                OCC_STATUS.append({'日期':str(period),'狀態':'market HTTP 200','命中':'EQUITY,INDEX,TOTAL','錯誤':''})
                print(f'  ✅ OCC 市場 {period}：{tab.日期.nunique()} 日')
            except Exception as exc:
                OCC_STATUS.append({'日期':str(period),'狀態':'market failed','錯誤':str(exc)})
                print(f'  ⚠️ OCC 市場 {period}: {exc}')
            time.sleep(.25)
    parts=[]
    for p in sorted(cache.glob('snapshot_*.csv'))+ (sorted(cache.glob('market_*.csv')) if OCC_MARKET_HISTORY else []):
        try:
            tab=pd.read_csv(p,keep_default_na=False)
            if not set(OCC_RAW_FIELDS).issubset(tab.columns): raise ValueError('invalid columns')
            ds=pd.to_datetime(tab['日期'],errors='raise')
            lower = max(START, (TODAY-pd.DateOffset(months=OCC_MONTHS-1)).replace(day=1)) if p.name.startswith('market_') else START
            tab=tab.loc[ds.between(lower,TODAY)]
            parts.append(tab)
        except Exception as exc: print('⚠️ 快取略過',p.name,exc)
    return pd.concat(parts,ignore_index=True).drop_duplicates(['日期','underlying','root','kind'],keep='last') if parts else pd.DataFrame(columns=OCC_RAW_FIELDS)


def occ_prices(ticker):
    import yfinance as yf
    data=yf.Ticker(ticker).history(start=START.strftime('%Y-%m-%d'),end=(TODAY+pd.Timedelta(days=1)).strftime('%Y-%m-%d'),auto_adjust=False)
    if data.empty or 'Close' not in data: raise ValueError('Yahoo 無收盤價')
    idx=pd.DatetimeIndex(data.index)
    if idx.tz is not None: idx=idx.tz_localize(None)
    return pd.DataFrame({'日期':idx.normalize(),'指數收盤':data['Close'].to_numpy()}).drop_duplicates('日期')


def occ_make_series(name, conf, raw, price=None):
    kind=conf['kind']; symbol=conf['roots'][0] if kind=='snapshot' else 'MARKET'
    base=raw.loc[raw.kind.eq(kind)&raw.underlying.eq(symbol)].copy()
    sub=base[base.root.isin(conf['roots'])].copy()
    if sub.empty: return pd.DataFrame(columns=OCC_FIELDS)
    grouped=sub.groupby('日期').agg(**{'Put未平倉量':('put','sum'),'Call未平倉量':('call','sum'),'實際根代碼':('root',lambda s:'+'.join(sorted(set(s)))),'擷取時間UTC':('captured_utc','max')}).reset_index()
    if kind=='snapshot':
        full=base.groupby('日期').agg(**{'全部Put OI':('put','sum'),'全部Call OI':('call','sum'),'全部根代碼':('root',lambda s:'+'.join(sorted(set(s))))}).reset_index()
        grouped=grouped.merge(full,on='日期',how='left')
        grouped['全部P/C(%)']=100*grouped['全部Put OI']/grouped['全部Call OI'].where(grouped['全部Call OI']>0)
        grouped=grouped.loc[grouped['實際根代碼'].eq('+'.join(sorted(conf['roots'])))].copy()
    if grouped.empty: return pd.DataFrame(columns=OCC_FIELDS)
    grouped['日期']=pd.to_datetime(grouped['日期']); grouped=grouped.sort_values('日期')
    grouped['總未平倉量']=grouped['Put未平倉量']+grouped['Call未平倉量']
    grouped[US_RATIO_COL]=100*grouped['Put未平倉量']/grouped['Call未平倉量'].where(grouped['Call未平倉量']>0)
    grouped['來源']='OCC Series Search（擷取日）' if kind=='snapshot' else 'OCC Daily Open Interest（月報表日期）'
    if price is None:
        try: price=occ_prices(conf['ticker'])
        except Exception as exc: print(f'  ⚠️ {name} 收盤價無法取得（OI 保留）：{exc}'); price=pd.DataFrame(columns=['日期','指數收盤'])
    if not price.empty:
        price=price.copy().sort_values('日期'); price['價格日期']=price['日期']
        if kind=='snapshot': grouped=pd.merge_asof(grouped,price,on='日期',direction='backward',allow_exact_matches=False,tolerance=pd.Timedelta(days=7))
        else: grouped=grouped.merge(price,on='日期',how='left')
    else: grouped=grouped.assign(指數收盤=float('nan'),價格日期=pd.NaT)
    return grouped.reindex(columns=OCC_FIELDS).reset_index(drop=True)


def half_parse_csv(data, root):
    '''嚴格核對 CSV 格式與 OI 的基本關係，拒絕 HTML/空表/成交量冒充。'''
    if isinstance(data, bytes):
        text = data.decode('utf-8-sig')
    else:
        text = str(data).lstrip('\ufeff')
    if text.lstrip().lower().startswith(('<html','<!doctype')):
        raise ValueError(f'{root}: 回傳 HTML，非 CSV')
    raw = pd.read_csv(io.StringIO(text), dtype={'date':str}, low_memory=False)
    raw.columns = [str(c).strip().lower().lstrip('\ufeff') for c in raw.columns]
    required = {'date','close','oi_calls','oi_puts','total_open_interest'}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f'{root}: 欠缺 {sorted(missing)}；實際欄位 {list(raw.columns)[:22]}')
    if raw.empty:
        raise ValueError(f'{root}: CSV 無資料')
    dates = raw['date'].astype(str).str.strip()
    # 官方格式 YYYYMMDD，兼容含連字符日期。
    dates = dates.str.replace(r'\.0$', '', regex=True)
    dates = pd.to_datetime(dates, format='%Y%m%d', errors='coerce').fillna(
            pd.to_datetime(dates, errors='coerce'))
    df = pd.DataFrame({'日期': dates})
    for column, output in [('oi_puts','Put未平倉量'), ('oi_calls','Call未平倉量'),
                           ('total_open_interest','總未平倉量'), ('close','原標的收盤')]:
        df[output] = pd.to_numeric(raw[column].astype(str).str.replace(',', '', regex=False),
                                   errors='coerce')
    df = df.dropna(subset=['日期','Put未平倉量','Call未平倉量'])
    df = df[(df['Put未平倉量'] >= 0) & (df['Call未平倉量'] > 0)]
    df = df.sort_values('日期').drop_duplicates('日期', keep='last')
    df = df[(df['日期'] >= START) & (df['日期'] <= TODAY)].copy()
    if df.empty:
        raise ValueError(f'{root}: 沒有 {START:%Y/%m/%d}～{TODAY:%Y/%m/%d} 可用資料')
    # 某些報價檔可能帶缺值 total_oi；只做警告，不覆寫來源。
    total = df['Put未平倉量'] + df['Call未平倉量']
    mismatch = df['總未平倉量'].notna() & ((df['總未平倉量'] - total).abs() > 1)
    if mismatch.any():
        print(f'  ⚠️ {root}: {int(mismatch.sum())} 天 total_open_interest 與兩側 OI 相加不一致；只用 Put＋Call 重算總量')
    df['總未平倉量'] = total
    df['P/C未平倉比率(%)'] = 100 * df['Put未平倉量'] / df['Call未平倉量']
    return df.reset_index(drop=True)


def half_fetch(root):
    # 別名只用於同一證券 BRK.B；成功後即停止，不重複加總。
    errors = []
    for symbol in HALF_SYMBOL_ALIASES.get(root, (root,)):
        try:
            frame, source, url = _half_fetch_one(symbol)
            frame.attrs['half_symbol'] = symbol
            return frame, source, url
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError('；'.join(errors))


def _half_fetch_one(root):
    '''只從官方公開 CSV 入口取得；舊快取限網站失敗時使用。'''
    url = f'{HALF_BASE}/{root}.csv'
    path = HIST_CACHE / f'{root}.csv'
    try:
        resp = session.get(url, timeout=(12, 55), headers={
           'Accept':'text/csv,text/plain,*/*',
           'Referer':f'https://halfonadouble.com/stock/{root}'})
        resp.raise_for_status()
        df = half_parse_csv(resp.content, root)
        path.write_bytes(resp.content)
        print(f'  ✅ {root:5s} | {len(df):4d} 日 | {df["日期"].min():%Y/%m/%d}～{df["日期"].max():%Y/%m/%d} | 網站 CSV')
        return df, 'Half on a Double（公開 CSV）', url
    except Exception as err:
        print(f'  ⚠️ {root} 線上取得失敗：{str(err)[:180]}')
        if path.exists():
            try:
                df = half_parse_csv(path.read_bytes(), root)
                print(f'  📁 {root} 改用先前快取：{len(df)} 日（非最新資料）')
                return df, 'Half on a Double（本地歷史快取）', url
            except Exception as e:
                print(f'  ⚠️ {root} 快取不可用：{str(e)[:90]}')
        # 手動放 /content/SPX.csv 等，確實需要下載阻擋時可恢復。
        userfile = OUT / f'{root}.csv'
        verified = OUT / 'PC_History_Verification_V2' / f'RAW_{root}.csv'
        if not userfile.exists() and verified.exists(): userfile = verified
        if userfile.exists():
            try:
                df = half_parse_csv(userfile.read_bytes(), root)
                print(f'  📁 {root} 使用手動提供的 CSV：{len(df)} 日')
                return df, 'Half on a Double（手動 CSV）', url
            except Exception as e:
                print(f'  ⚠️ {root} 手動 CSV 不符：{str(e)[:100]}')
        raise RuntimeError(f'{root} 完整歷史來源不可用（無快取）；請點開 {url} 檢查網站或將 {root}.csv 放入 DATA_DIR') from err


def half_merge_spx(spx, spxw):
    '''確保兩側同日才加總，不把 SPXW 缺日視為 0，也不使用前值。'''
    a=spx[['日期','Put未平倉量','Call未平倉量','原標的收盤']].rename(columns={
        'Put未平倉量':'spx_put','Call未平倉量':'spx_call','原標的收盤':'指數收盤'})
    b=spxw[['日期','Put未平倉量','Call未平倉量']].rename(columns={
        'Put未平倉量':'spxw_put','Call未平倉量':'spxw_call'})
    joined = pd.merge(a,b,how='inner',on='日期',validate='one_to_one')
    joined['Put未平倉量']=joined['spx_put']+joined['spxw_put']
    joined['Call未平倉量']=joined['spx_call']+joined['spxw_call']
    joined['總未平倉量']=joined['Put未平倉量']+joined['Call未平倉量']
    joined[US_RATIO_COL]=100*joined['Put未平倉量']/joined['Call未平倉量']
    joined['來源']='Half on a Double；SPX＋SPXW（同日加總）'
    return joined[['日期','Put未平倉量','Call未平倉量','總未平倉量',US_RATIO_COL,'指數收盤','來源',
                   'spx_put','spx_call','spxw_put','spxw_call']].sort_values('日期').reset_index(drop=True)


def half_make_series(name, cfg, frames):
    roots=cfg['roots']
    if len(roots)==2:
        out = half_merge_spx(frames[roots[0]],frames[roots[1]])
        out['來源'] = '；'.join(frames[r].attrs.get('fetch_source','Half on a Double') for r in roots)+'；同日加總'
        return out
    f=frames[roots[0]].copy()
    f=f.rename(columns={'原標的收盤':'指數收盤'})
    f['來源']=frames[roots[0]].attrs.get('fetch_source','Half on a Double')+'；'+frames[roots[0]].attrs.get('half_symbol', roots[0])
    return f[['日期','Put未平倉量','Call未平倉量','總未平倉量',US_RATIO_COL,'指數收盤','來源']]


def hybrid_make_series(name, conf, frames, raw):
    """Separate source columns. Date of OCC snapshot is estimated, never relabel cache."""
    roots=conf['roots']; cols=['日期','Put未平倉量','Call未平倉量','總未平倉量',US_RATIO_COL,'指數收盤','來源']
    hist=half_make_series(name,conf,frames) if all(r in frames for r in roots) else pd.DataFrame(columns=cols)
    if len(roots)==2 and not hist.empty:
        hist=hist.rename(columns={'spx_put':'VIX合計來源_Put','spx_call':'VIX合計來源_Call','spxw_put':'VIXW合計來源_Put','spxw_call':'VIXW合計來源_Call'})
        hist['來源']='Half on a Double；VIX＋VIXW（同日加總）'
    hist['日期']=pd.to_datetime(hist['日期'])
    # VIX only, on its own dates, including dates where VIXW is missing.
    if roots==('VIX','VIXW') and 'VIX' in frames:
        v=frames['VIX'][['日期','Put未平倉量','Call未平倉量',US_RATIO_COL,'原標的收盤']].rename(columns={'Put未平倉量':'VIX Put OI','Call未平倉量':'VIX Call OI',US_RATIO_COL:'VIX單獨P/C(%)','原標的收盤':'VIX價格'})
        hist=hist.merge(v,on='日期',how='outer',validate='one_to_one')
        hist['指數收盤']=hist['指數收盤'].combine_first(hist['VIX價格'])
    # Get OCC summary without redundant Yahoo price download; historical price already available.
    snap=occ_make_series(name,conf,raw,price=pd.DataFrame(columns=['日期','指數收盤']))
    if not snap.empty:
        # A report-date calendar supplies an estimate of previous US session only.
        # If unavailable or stale, retain capture date in exports and plot snapshot at the capture date with a distinct marker.
        market=pd.to_datetime(raw.loc[raw.kind.eq('market'),'日期'],errors='coerce').dropna().drop_duplicates().sort_values()
        snap=snap.rename(columns={'日期':'OCC擷取日期','Put未平倉量':'OCC Put OI','Call未平倉量':'OCC Call OI','總未平倉量':'OCC Total OI',US_RATIO_COL:'OCC P/C(%)','來源':'OCC來源'})
        def prior(d):
            days=market[market.lt(d)]
            return days.iloc[-1] if len(days) and (d-days.iloc[-1]).days<=4 else pd.NaT
        snap['OCC推定結算日期']=snap['OCC擷取日期'].map(prior)
        snap['日期']=snap['OCC推定結算日期'].fillna(snap['OCC擷取日期'])
        snap['OCC日期口徑']=snap['OCC推定結算日期'].notna().map({True:'推定前一美股交易日（非官方標示）',False:'僅擷取日；結算日未確認'})
        snap=snap.sort_values('擷取時間UTC').drop_duplicates('日期',keep='last')
        hist=hist.merge(snap.drop(columns=['指數收盤','價格日期'],errors='ignore'),on='日期',how='outer',validate='one_to_one')
    else:
        for col in ['OCC Put OI','OCC Call OI','OCC P/C(%)']: hist[col]=float('nan')
    # Historical pricing remains a distinct source. Only exact-date price fallback.
    if hist['指數收盤'].isna().all() and not hist.empty:
        try:
            prices=occ_prices(conf['ticker']).rename(columns={'指數收盤':'Yahoo收盤'})
            hist=hist.merge(prices,on='日期',how='left')
            hist['指數收盤']=hist['指數收盤'].combine_first(hist['Yahoo收盤'])
        except Exception as exc: print('⚠️ 價格備援失敗:',name,exc)
    return hist.sort_values('日期').reset_index(drop=True)


def hybrid_fig(name, conf, df):
    base_conf=dict(conf,provider='Half',kind='history',hybrid=False)
    fig=half_fig(name,base_conf,df)
    fig.data[0].name='Half 歷史 P/C（VIX＋VIXW）' if len(conf['roots'])==2 else 'Half 歷史 P/C'
    fig.data[0].mode='lines+markers' if df[US_RATIO_COL].notna().sum()==1 else 'lines'
    if 'VIX單獨P/C(%)' in df:
        fig.add_trace(go.Scatter(x=df['日期'],y=df['VIX單獨P/C(%)'],name='Half VIX 單獨 P/C',mode='lines',line=dict(color='#138A72',width=2),connectgaps=False,hovertemplate='VIX 單獨：%{y:.2f}%<extra></extra>'))
    if 'OCC P/C(%)' in df:
        for estimated,label,color in [(True,'OCC 官方 OI（推定結算日）','#C83C50'),(False,'OCC 官方 OI（僅擷取日）','#9D526F')]:
            if 'OCC推定結算日期' not in df: continue
            mask=df['OCC P/C(%)'].notna() & (df['OCC推定結算日期'].notna()==estimated)
            d=df.loc[mask]
            if d.empty: continue
            fig.add_trace(go.Scatter(x=d['日期'],y=d['OCC P/C(%)'],name=label,mode='markers',marker=dict(color=color,size=9,symbol='circle' if estimated else 'diamond'),customdata=d[['OCC Put OI','OCC Call OI','OCC擷取日期','OCC日期口徑']].astype(str).to_numpy(),hovertemplate='OCC P/C: %{y:.2f}%<br>Put %{customdata[0]} / Call %{customdata[1]}<br>擷取日 %{customdata[2]}<br>%{customdata[3]}<extra></extra>'))
    fig.update_layout(title_text=name+'｜歷史 OI＋OCC 獨立快照',legend=dict(orientation='h',x=.02,y=1.15),margin=dict(l=83,r=93,t=185,b=105))
    return fig


def half_fig(name, conf, df):
    if conf.get('hybrid'): return hybrid_fig(name,conf,df)
    fig=go.Figure()
    fig.add_trace(go.Scatter(x=df['日期'], y=df[US_RATIO_COL], mode='lines+markers' if conf.get('kind')=='snapshot' or df[US_RATIO_COL].notna().sum()==1 else 'lines', name='P/C OI（%）',
       line={'color':'#7754BC','width':2.2}, connectgaps=False,
       hovertemplate='%{x|%Y-%m-%d}<br>P/C OI: %{y:.2f}%<extra></extra>'))
    fig.add_trace(go.Scatter(x=df['日期'], y=df['指數收盤'], mode='lines+markers' if conf.get('kind')=='snapshot' else 'lines',name=conf['price']+' 收盤',
       line={'color':'#E08919','width':2}, yaxis='y2',connectgaps=False,
       hovertemplate='%{x|%Y-%m-%d}<br>收盤: %{y:,.2f}<extra></extra>'))
    fig.update_layout(template='plotly_white',width=1350,height=710,
       title={'text':name+'｜Put/Call OI × 標的價格｜'+('OCC 擷取快照' if conf.get('kind')=='snapshot' else 'OCC 市場歷史' if conf.get('provider')=='OCC' else '近三年'),'x':.02,'y':.98,
              'xanchor':'left','yanchor':'top','font':{'size':22}},
       font={'family':'Noto Sans CJK TC, Microsoft JhengHei, Arial','size':12},
       showlegend=True, legend={'orientation':'h','x':.02,'y':1.16,'xanchor':'left','yanchor':'top'},
       margin={'l':83,'r':93,'t':175,'b':105},
       xaxis={'title':'日期','range':[START,TODAY],'rangeselector':{'buttons':[
          {'count':3,'label':'3個月','step':'month','stepmode':'backward'},
          {'count':1,'label':'1年','step':'year','stepmode':'backward'},
          {'count':3,'label':'3年','step':'year','stepmode':'backward'},
          {'step':'all','label':'全部'}]},'rangeslider':{'visible':True,'thickness':.07}},
       yaxis={'title':'Put OI / Call OI (%)', 'ticksuffix':'%','zeroline':False},
       yaxis2={'title':conf['price']+'（點／美元）','overlaying':'y','side':'right','showgrid':False},
       hovermode='x unified')
    if conf.get('provider')=='OCC':
        fig.update_xaxes(title_text='紐約擷取日期／先前收盤' if conf.get('kind')=='snapshot' else 'OCC 報表日期／同日期收盤')
        if conf.get('kind')=='snapshot' and not df.empty:
            fig.update_xaxes(range=[min(df['日期'].min(),TODAY-pd.Timedelta(days=14)),TODAY+pd.Timedelta(days=1)])
        if '實際根代碼' in df:
            fig.data[0].customdata=df[['Put未平倉量','Call未平倉量','實際根代碼']].to_numpy()
            fig.data[0].hovertemplate='%{x|%Y-%m-%d}<br>P/C OI: %{y:.2f}%<br>Put OI: %{customdata[0]:,}<br>Call OI: %{customdata[1]:,}<br>代碼: %{customdata[2]}<extra></extra>'
    fig.add_hline(y=100,line_color='#9099aa',line_dash='dash',opacity=.5)
    if df.empty:
        fig.add_annotation(text='歷史來源不可用；未以 0 填補',xref='paper',yref='paper',x=.5,y=.55,
                           showarrow=False,font={'size':18,'color':'#bf3646'})
    return fig


def half_card(name,conf,fig,meta,active_range='all'):
    suf=conf['key']; json_spec=json.dumps(plot_payload(fig),ensure_ascii=False,cls=PlotlyJSONEncoder).replace('</','<\\/')
    legend=''.join(f'<button class="legend-btn" type="button" data-trace="{i}" aria-pressed="true"><span class="legend-line" style="background:{esc(str(tr.line.color or tr.marker.color or "#777"))}"></span>{esc(tr.name or "曲線")}</button>' for i,tr in enumerate(fig.data))
    ranges=''.join(f'<button type="button" class="range-btn{(" active" if k==active_range else "")}" data-range="{k}">{v}</button>'
          for k,v in [('3m','3個月'),('1y','1年'),('3y','3年'),('all','全部')])
    is_occ=conf.get('provider')=='OCC'
    source_link=('https://www.theocc.com/market-data/market-data-reports/volume-and-open-interest/open-interest' if conf.get('kind')=='market' else OCC_SITE) if is_occ else HALF_SITE
    source_label='OCC 官方 OI；Yahoo Finance 收盤價' if is_occ else 'Half on a Double'
    if conf.get('hybrid'): source_link=HALF_SITE; source_label='Half on a Double 歷史；另有 OCC Series Search 獨立快照'
    description=(f'{meta["n"]} 個主序列有效日期｜{meta["range"] or "無資料"}｜{meta["notes"]}；最新 P/C={meta["ratio"]}；Put OI={meta["last_put"]}；Call OI={meta["last_call"]}；不同 OI 來源不拼接。')
    if conf.get('hybrid'): description += f'｜OCC 快照 {meta.get("occ_n",0)} 日；最新 OCC P/C {meta.get("occ_ratio","無")}；VIX 單獨 {meta.get("vix_n",0)} 日（若適用）'
    return f'''<article class="card" id="section-{suf}" data-suffix="{suf}" data-start="{START:%Y-%m-%d}" data-end="{TODAY:%Y-%m-%d}">
    <header class="card-header"><h2>{esc(name)} <span class="version">V22 歷史 OI</span></h2>
    <p>左軸 P/C 未平倉比率｜右軸價格｜實際歷史有效值，不補 0、不前向補值</p></header>
    <div class="legendbar"><nav class="legend">{legend}</nav></div>
    <div class="rangebar"><nav class="ranges">{ranges}</nav></div>
    <div class="chart-area"><div class="chart-host" id="plot-{suf}"></div></div>
    <div class="foot">{esc(description)}<br>來源：<a href="{source_link}">{esc(source_label)}</a>；僅供個人研究，公開再散布遵守原站授權。</div>
    <script type="application/json" id="spec-{suf}">{json_spec}</script></article>'''


def half_html(path,figs,metas,combined=False):
    keys=list(figs)
    title=f'美股 Put/Call OI 歷史｜{len(keys)} 組總覽｜最長三年' if combined else keys[0]+'｜P/C OI 歷史'
    nav=('<nav class="jump">'+''.join(f'<a href="#section-{US_META[k]["key"]}">{esc(k)}</a>' for k in keys)+'</nav>') if combined else ''
    cards='\n'.join(half_card(k,US_META[k],figs[k],metas[k]) for k in keys)
    page=f'''<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title>
    <style>{CSS}</style><script src="plotly.min.js"></script></head><body><main class="page">
    <header class="top"><h1>{esc(title)} <span class="version">V22 歷史未平倉量</span></h1>
    <p>分析期間 {START:%Y/%m/%d}～{TODAY:%Y/%m/%d}｜七十五組 Half on a Double 歷史；七十組 OCC 快照獨立顯示；三組 OCC 市場月報表歷史（預設 {OCC_MONTHS} 個月）＋Yahoo Finance；缺值不補 0</p><p>{esc(OCC_EXPLAIN)}</p>{nav}</header>
    {cards}</main><script>{JS}</script></body></html>'''
    Path(path).write_text(page,encoding='utf-8')


# ========================== 美股報表／CSV／Excel ==========================

def append_output(exported, path):
    path = Path(path)
    if path not in exported:
        exported.append(path)
    return path


def us_metadata(name, conf, df):
    if conf.get('hybrid'):
        primary=df.loc[df[US_RATIO_COL].notna()].copy()
        base=us_metadata(name,dict(conf,hybrid=False,provider='Half'),primary)
        o=df.loc[df['OCC P/C(%)'].notna()] if 'OCC P/C(%)' in df else df.iloc[:0]
        base.update(occ_n=len(o),occ_ratio=f'{o.iloc[-1]["OCC P/C(%)"]:.2f}%' if len(o) else '無',occ_capture=str(o.iloc[-1]['OCC擷取日期'].date()) if len(o) else '',vix_n=int(df['VIX單獨P/C(%)'].notna().sum()) if 'VIX單獨P/C(%)' in df else 0,source='Half on a Double 歷史（主序列）；OCC Series Search 快照（獨立）',data_url=base['data_url']+'; '+'; '.join(OCC_URL+'?symbolType=U&symbol='+alias.replace(' ','%20') for alias in OCC_QUERY_ALIASES.get(conf['roots'][0],(conf['roots'][0],))))
        return base
    n = len(df)
    drange = (f'{df["日期"].min():%Y/%m/%d}～{df["日期"].max():%Y/%m/%d}' if n else '')
    return {
        'n': n,
        'range': drange,
        'ratio': f'{df[US_RATIO_COL].iloc[-1]:.2f}%' if n and pd.notna(df[US_RATIO_COL].iloc[-1]) else '無',
        'last_put': int(df['Put未平倉量'].iloc[-1]) if n else None,
        'last_call': int(df['Call未平倉量'].iloc[-1]) if n else None,
        'last_date': df['日期'].max().strftime('%Y-%m-%d') if n else '',
        'notes': conf['note'] + ((' 最新實際根代碼：'+str(df['實際根代碼'].iloc[-1])) if n and '實際根代碼' in df else ''),
        'source': (('OCC Series Search 擷取快照；Yahoo Finance' if conf.get('kind')=='snapshot' else 'OCC Daily Open Interest 市場彙總；Yahoo Finance') if conf.get('provider')=='OCC' else 'Half on a Double（第三方逐日選擇權 OI 彙總）') if n else ('OCC 未取得資料' if conf.get('provider')=='OCC' else '資料來源無法取得'),
        'raw_symbols': '+'.join(conf['roots']),
        'data_url': (OCC_MARKET_URL if conf.get('kind')=='market' else '; '.join(OCC_URL+'?symbolType=U&symbol='+alias.replace(' ','%20') for alias in OCC_QUERY_ALIASES.get(conf['roots'][0],(conf['roots'][0],)))) if conf.get('provider')=='OCC' else '; '.join(f'{HALF_BASE}/{alias}.csv' for root in conf['roots'] for alias in HALF_SYMBOL_ALIASES.get(root,(root,))),
    }


def rebuild_us_exports(report, figs, dfs, metas, exported):
    """固定七十八組與 Widget 自選股共用一份總覽、明細 Excel、驗證 CSV。"""
    report = Path(report)
    combined = append_output(exported, report / '美股_全部自選及預設_P_C_OI_總覽_V22.html')
    half_html(combined, figs, metas, True)
    summary = pd.DataFrame([
        {'標的': name, '有效日期數': meta['n'], '涵蓋期間': meta['range'],
         '最後資料日期': meta['last_date'], '最新Put OI': meta['last_put'],
         '最新Call OI': meta['last_call'], '最新P/C': meta['ratio'],
         '標的口徑': meta['notes'], '來源': meta['source'],
         '資料下載網址': meta['data_url'], 'OCC快照日期數':meta.get('occ_n'), 'OCC最新P/C':meta.get('occ_ratio'), 'OCC最新擷取日':meta.get('occ_capture'), 'VIX單獨歷史日數':meta.get('vix_n')}
        for name, meta in metas.items()
    ])
    csv_file = append_output(exported, report / '美股_全部自選及預設_歷史OI_驗證總表_V22.csv')
    summary.to_csv(csv_file, index=False, encoding='utf-8-sig')
    workbook = append_output(exported, report / '美股_全部自選及預設_P_C_OI_V22.xlsx')
    with pd.ExcelWriter(workbook, engine='xlsxwriter', datetime_format='yyyy-mm-dd') as writer:
        summary.to_excel(writer, sheet_name='資料核驗', index=False)
        sh = writer.sheets['資料核驗']
        sh.freeze_panes(1, 1)
        sh.set_column(0, 0, 42)
        sh.set_column(1, 7, 24)
        sh.set_column(8, 10, 55)
        for name, df in dfs.items():
            key = US_META[name]['key'][:31]
            df.to_excel(writer, sheet_name=key, index=False)
            ws = writer.sheets[key]
            ws.freeze_panes(1, 1)
            ws.set_column(0, 0, 18)
            ws.set_column(1, 5, 23)
            ws.set_column(6, 13, 34)
    return summary


def build_us_report(report, exported):
    print('\n' + '=' * 80)
    print(f'V22 美股 Put/Call OI｜{len(US_META)} 組圖＋可自行輸入股票／ETF 代碼')
    print(f'來源：{sum(c.get("provider") != "OCC" or bool(c.get("hybrid")) for c in US_META.values())} 組 Half on a Double 歷史；{sum(c.get("kind") == "snapshot" for c in OCC_META.values())} 組 OCC 快照＋{sum(c.get("kind") == "market" for c in OCC_META.values())} 組市場歷史；不同 OI 來源不拼接。')
    print('P/C OI (%) = Put 未平倉量 ÷ Call 未平倉量 × 100；不是交易量比率，也不是法人 BP/SP。')
    print(OCC_EXPLAIN)
    print(f'OCC 市場月報表：預設 {OCC_MONTHS} 個月；個股歷史：最長 {YEARS} 年。')
    print('=' * 80)
    report = Path(report)
    report.mkdir(parents=True, exist_ok=True)
    frames = {}
    failures = {}
    roots = list(dict.fromkeys(r for cfg in US_META.values() if cfg.get('provider') != 'OCC' or cfg.get('hybrid') for r in cfg['roots']))
    for root in roots:
        try:
            frames[root], source, url = half_fetch(root)
            frames[root].attrs['fetch_source'] = source
            raw = report / f'{root}_每日OI_原始來源整理_V22.csv'
            frames[root].to_csv(raw, index=False, encoding='utf-8-sig', date_format='%Y-%m-%d')
            append_output(exported, raw)
        except Exception as exc:
            failures[root] = str(exc)
            print(f'  ❌ {root} 沒有有效歷史資料：{str(exc)[:150]}')
    print(f'\n[OCC] {sum(c.get("kind") == "snapshot" for c in OCC_META.values())} 組 Series Search 最新快照；另下載市場月報表。')
    try:
        occ_raw = occ_fetch_history()
    except Exception as exc:
        print('⚠️ OCC 歷史抓取失敗：',exc)
        occ_raw = pd.DataFrame(columns=OCC_RAW_FIELDS)
    occ_status_path = append_output(exported, report / 'OCC_下載驗證_V22.csv')
    pd.DataFrame(OCC_STATUS, columns=['日期','狀態','有效根代碼數','命中','錯誤']).to_csv(occ_status_path,index=False,encoding='utf-8-sig')
    occ_raw.to_csv(append_output(exported,report / 'OCC_快照及市場根代碼OI_V22.csv'),index=False,encoding='utf-8-sig')
    dfs, figs, metas = {}, {}, {}
    for name, conf in US_META.items():
        missing = [r for r in conf['roots'] if r not in frames]
        if conf.get('hybrid'):
            df=hybrid_make_series(name,conf,frames,occ_raw)
        elif conf.get('provider') == 'OCC':
            df = occ_make_series(name, conf, occ_raw)
        elif missing:
            df = pd.DataFrame(columns=['日期', 'Put未平倉量', 'Call未平倉量',
                          '總未平倉量', US_RATIO_COL, '指數收盤', '來源'])
        else:
            df = half_make_series(name, conf, frames)
        dfs[name] = df
        meta = us_metadata(name, conf, df)
        metas[name] = meta
        figs[name] = half_fig(name, conf, df)
        csv_path = report / f'{conf["key"]}_P_C_OI_V22.csv'
        df.to_csv(csv_path, index=False, encoding='utf-8-sig', date_format='%Y-%m-%d')
        append_output(exported, csv_path)
        html_path = report / f'{conf["key"]}_P_C_OI_V22.html'
        half_html(html_path, {name: figs[name]}, {name: meta})
        append_output(exported, html_path)
        if len(df) and (TODAY - df['日期'].max()).days > 7:
            print(f'  ⚠️ {name}: 最後資料日期 {meta["last_date"]}，已超過 7 天未更新')
        print(f'  → {name:32s} | 歷史 {meta["n"]:4d} 日 | {meta["range"] or "無歷史"} | 最新P/C: {meta["ratio"]}'
              + (f' | OCC 快照 {meta.get("occ_n", 0)} 日 | OCC P/C: {meta.get("occ_ratio", "無")}' if conf.get('hybrid') else ''))
    category_path = append_output(exported, report / 'OCC_三大分類說明_V22.txt')
    category_path.write_text(OCC_EXPLAIN + '\n' + '\n'.join(k+': '+v for k,v in OCC_CATEGORY_NOTES.items()) + '\n官方月報：'+OCC_MARKET_URL+'\n', encoding='utf-8')
    summary = rebuild_us_exports(report, figs, dfs, metas, exported)
    print('\n📊 美股資料核驗總表：\n' + summary[['標的', '有效日期數', '最後資料日期', '最新P/C','OCC快照日期數','OCC最新P/C','VIX單獨歷史日數']].to_string(index=False))
    if failures:
        print('\n⚠️ 這些根代碼沒有下載成功（不會造假補值）：', failures)
    print('來源／使用授權：' + HALF_SITE + '；' + OCC_SITE)
    return figs, dfs, metas


def regenerate_zip(exported, zip_path):
    """每次自選股產生後都更新同一個 ZIP。只壓縮確實存在的檔案。"""
    zip_path = Path(zip_path)
    tmp = zip_path.with_name(zip_path.name + '.tmp')
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in dict.fromkeys(map(Path, exported)):
            if path.is_file():
                z.write(path, arcname=path.name)
    tmp.replace(zip_path)
    return zip_path


