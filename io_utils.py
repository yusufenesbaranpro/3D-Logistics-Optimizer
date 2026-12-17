"""File import for the 3D Logistics Optimizer: parsing, column detection and
validation of item and container tables.

Kept free of Streamlit so it can be imported and tested on its own.
Supported formats: CSV, Excel (.xlsx/.xls), XML and JSON. Column names are
matched in English and Turkish (see normalize_columns).
"""
import json
import math
import re
import xml.etree.ElementTree as ET
from io import StringIO

import pandas as pd


# Limits that keep a run responsive on Streamlit Cloud
MAX_QTY_PER_ROW = 500
MAX_TOTAL_ITEMS = 1000

# Columns kept after validation (weight in kg; max_weight 0 = no limit)
ITEM_COLUMNS = ['name', 'w', 'h', 'd', 'qty', 'weight']
BIN_COLUMNS = ['w', 'h', 'd', 'max_weight']


def decode_text(raw: bytes) -> str:
    """Decode uploaded text, trying UTF-8 first, then the Turkish Windows code page."""
    for encoding in ('utf-8-sig', 'cp1254'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode('latin-1')


def parse_csv(file) -> pd.DataFrame:
    """Parse a CSV file, picking the separator that yields the most columns.

    A semicolon-separated file is assumed to use decimal commas
    (the default of Turkish/European Excel exports).
    """
    content = decode_text(file.read())
    best = None
    for sep in [',', ';', '\t']:
        try:
            df = pd.read_csv(StringIO(content), sep=sep, decimal=',' if sep == ';' else '.')
        except Exception:
            continue
        if best is None or len(df.columns) > len(best.columns):
            best = df
    if best is None:
        return pd.read_csv(StringIO(content))
    return best


def parse_excel(file) -> pd.DataFrame:
    """Parse an Excel file: .xlsx via openpyxl, legacy .xls via xlrd."""
    engine = 'xlrd' if file.name.lower().endswith('.xls') else 'openpyxl'
    return pd.read_excel(file, engine=engine)


def _xml_value(text: str):
    """Convert XML text to a finite number when possible, otherwise keep the text."""
    text = text.strip()
    try:
        value = float(text.replace(',', '.'))
    except ValueError:
        return text
    if not math.isfinite(value):
        return text
    return int(value) if value.is_integer() else value


def parse_xml(file) -> pd.DataFrame:
    """Parse XML. Each child of the root is one record; its fields may be
    child elements (<item><w>10</w></item>) or attributes (<item w="10"/>)."""
    root = ET.fromstring(decode_text(file.read()))
    
    records = []
    for child in root:
        record = {}
        for key, value in child.attrib.items():
            record[key.strip().lower()] = _xml_value(value)
        for field in child:
            record[field.tag.strip().lower()] = _xml_value(field.text or '')
        if record:
            records.append(record)
    
    return pd.DataFrame(records)


def parse_json(file) -> pd.DataFrame:
    """Parse JSON file. Expects a list of objects."""
    data = json.loads(decode_text(file.read()))
    if isinstance(data, list):
        return pd.DataFrame(data)
    elif isinstance(data, dict):
        # Check for common wrapper keys
        for key in ['items', 'bins', 'data', 'records']:
            if key in data and isinstance(data[key], list):
                return pd.DataFrame(data[key])
        return pd.DataFrame([data])
    return pd.DataFrame()


def parse_uploaded_file(file) -> pd.DataFrame:
    """Route to correct parser based on file extension."""
    name = file.name.lower()
    if name.endswith('.csv'):
        return parse_csv(file)
    elif name.endswith(('.xlsx', '.xls')):
        return parse_excel(file)
    elif name.endswith('.xml'):
        return parse_xml(file)
    elif name.endswith('.json'):
        return parse_json(file)
    else:
        raise ValueError(f"Unsupported file format: {name}")


_TR_FOLD = str.maketrans({'ı': 'i', 'ş': 's', 'ğ': 'g', 'ü': 'u', 'ö': 'o', 'ç': 'c', '\u0307': None})


def fold_header(text) -> str:
    """Lower-case a header and fold Turkish letters to ASCII.

    'GENİŞLİK', 'Genişlik' and 'genislik' all become 'genislik'. Plain
    str.lower() alone turns 'İ' into 'i' + a combining dot, which breaks matching.
    """
    return str(text).strip().lower().translate(_TR_FOLD)


_UNIT_SUFFIX = re.compile(r'[\s_\-]*(cm|mm|kg)$')
_BRACKETS = re.compile(r'[(\[].*?[)\]]')


def strip_units(folded: str) -> str:
    """Drop unit hints from a folded header: 'en (cm)' -> 'en', 'boy_cm' -> 'boy',
    'agirlik [kg]' -> 'agirlik'. Lets short exact names like 'en' or 'boy'
    match even when the file adds a unit."""
    base = _BRACKETS.sub('', folded).strip()
    return _UNIT_SUFFIX.sub('', base).strip() or folded


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize column names to expected format.
    
    Uses keyword-contains matching so columns like 'Width_cm', 
    'Height_mm', 'Depth_in', 'item_name' are all correctly detected.
    Exact matches win over partial matches, and in partial matching the
    dimension keywords win over name keywords ('Item Width' is a width).
    Turkish 'boy' is ambiguous: with a separate height column (En/Boy/Yükseklik)
    it means length (depth); otherwise (En/Boy/Derinlik) it means height.
    """
    folded_headers = {fold_header(c) for c in df.columns}
    has_height_col = any(strip_units(f) in {'h', 'height', 'yukseklik'} or 'height' in f or 'yukseklik' in f
                         for f in folded_headers)
    boy_target = 'd' if has_height_col else 'h'

    # (target_name, exact_matches, contains_keywords), all in folded form
    rules = [
        ('w',
         {'w', 'width', 'genislik', 'en'},
         ['width', 'genislik']),
        ('h',
         {'h', 'height', 'yukseklik'} | ({'boy'} if boy_target == 'h' else set()),
         ['height', 'yukseklik']),
        ('d',
         {'d', 'depth', 'derinlik', 'uzunluk', 'length'} | ({'boy'} if boy_target == 'd' else set()),
         ['depth', 'derinlik', 'uzunluk', 'length']),
        ('qty',
         {'qty', 'quantity', 'count', 'adet', 'miktar', 'sayi'},
         ['qty', 'quantity', 'adet', 'miktar']),
        ('max_weight',
         {'max_weight', 'maxweight', 'capacity', 'kapasite', 'payload', 'max_load'},
         ['max weight', 'maxweight', 'capacity', 'kapasite', 'payload', 'max load', 'azami']),
        ('weight',
         {'weight', 'agirlik', 'kg'},
         ['weight', 'agirlik']),
        ('name',
         {'name', 'item_name', 'item', 'isim', 'ad', 'urun', 'adi', 'product', 'label'},
         ['name', 'item', 'isim', 'urun', 'product', 'label']),
    ]
    
    col_map = {}
    mapped_targets = set()  # Prevent duplicate mappings
    
    # Pass 1: Exact matches (highest priority), ignoring unit hints like '(cm)'
    for col in df.columns:
        folded = fold_header(col)
        base = strip_units(folded)
        for target, exact_set, _ in rules:
            if target not in mapped_targets and (folded in exact_set or base in exact_set):
                col_map[col] = target
                mapped_targets.add(target)
                break
    
    # Pass 2: Contains-keyword matches (for remaining unmapped columns)
    for col in df.columns:
        if col in col_map:
            continue
        cleaned = fold_header(col).replace('_', ' ').replace('-', ' ')
        for target, _, keywords in rules:
            if target not in mapped_targets and any(kw in cleaned for kw in keywords):
                col_map[col] = target
                mapped_targets.add(target)
                break
    
    df = df.rename(columns=col_map)
    return df


def to_number(series: pd.Series) -> pd.Series:
    """Convert a column to numbers, accepting decimal commas ('12,5').
    Non-numeric and non-finite values (inf) become NaN."""
    if series.dtype == object or pd.api.types.is_string_dtype(series):
        series = series.astype(str).str.strip().str.replace(',', '.', regex=False)
    values = pd.to_numeric(series, errors='coerce')
    return values.where(values.abs() != float('inf'))


def validate_items_df(df: pd.DataFrame) -> tuple:
    """Validate DataFrame for item import. Returns (is_valid, message, cleaned_df)."""
    required = ['w', 'h', 'd']
    missing = [c for c in required if c not in df.columns]
    if missing:
        return False, f"Missing required columns: {', '.join(missing)}. Found: {', '.join(df.columns)}", df
    
    # Add defaults
    if 'name' not in df.columns:
        df['name'] = [f"Item {i+1}" for i in range(len(df))]
    if 'qty' not in df.columns:
        df['qty'] = 1
    
    if 'weight' not in df.columns:
        df['weight'] = 0.0
    
    # Convert to numeric (accepts decimal commas; inf/text become NaN)
    for col in ['w', 'h', 'd', 'qty', 'weight']:
        df[col] = to_number(df[col])
    
    # Drop rows with NaN in critical columns
    before = len(df)
    df = df.dropna(subset=['w', 'h', 'd'])
    dropped = before - len(df)

    df['qty'] = df['qty'].fillna(1)
    df['weight'] = df['weight'].fillna(0.0)

    # Reject non-physical rows: dimensions > 0, 1 <= qty <= limit, weight >= 0
    bad_dims = (df[['w', 'h', 'd']] <= 0).any(axis=1)
    bad_qty = (df['qty'] < 1) | (df['qty'] > MAX_QTY_PER_ROW)
    bad_weight = df['weight'] < 0
    invalid = bad_dims | bad_qty | bad_weight
    rejected = int(invalid.sum())
    df = df[~invalid].copy()
    df['qty'] = df['qty'].astype(int)
    df = df[ITEM_COLUMNS]

    if df.empty:
        return False, (
            "No valid rows to import. Dimensions must be greater than 0, "
            f"quantity between 1 and {MAX_QTY_PER_ROW} and weight not negative."
        ), df

    msg = f"✅ {len(df)} items ready to import."
    if dropped > 0:
        msg += f" ({dropped} rows skipped due to invalid data)"
    if rejected > 0:
        msg += (f" ({rejected} rows rejected: dimensions must be > 0, quantity 1–{MAX_QTY_PER_ROW}"
                " and weight ≥ 0)")

    return True, msg, df


def validate_bins_df(df: pd.DataFrame) -> tuple:
    """Validate DataFrame for bin import. Returns (is_valid, message, cleaned_df)."""
    required = ['w', 'h', 'd']
    missing = [c for c in required if c not in df.columns]
    if missing:
        return False, f"Missing required columns: {', '.join(missing)}. Found: {', '.join(df.columns)}", df
    
    # Optional load limit; a plain 'weight' column on a container is its limit
    if 'max_weight' not in df.columns:
        df['max_weight'] = df['weight'] if 'weight' in df.columns else 0.0
    
    for col in ['w', 'h', 'd', 'max_weight']:
        df[col] = to_number(df[col])
    df['max_weight'] = df['max_weight'].fillna(0.0)
    
    before = len(df)
    df = df.dropna(subset=['w', 'h', 'd'])
    dropped = before - len(df)

    # Reject containers with a zero or negative dimension or a negative load limit
    invalid = (df[['w', 'h', 'd']] <= 0).any(axis=1) | (df['max_weight'] < 0)
    rejected = int(invalid.sum())
    df = df[~invalid].copy()[BIN_COLUMNS]

    if df.empty:
        return False, "No valid rows to import. Container dimensions must be greater than 0.", df

    msg = f"✅ {len(df)} containers ready to import."
    if dropped > 0:
        msg += f" ({dropped} rows skipped due to invalid data)"
    if rejected > 0:
        msg += f" ({rejected} rows rejected: dimensions must be > 0 and load limit ≥ 0)"

    return True, msg, df
