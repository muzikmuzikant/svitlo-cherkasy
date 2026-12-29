#!/usr/bin/env python3
"""Conservative public-data importer for Svitlo Cherkasy.
Confirmed omissions mean no planned outages; source failures never do.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import logging
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
BASE = 'https://www.cherkasyoblenergo.com'
TZ = ZoneInfo('Europe/Kyiv')
QUEUE = [f'{i}.{j}' for i in range(1, 7) for j in (1, 2)]
UA_MONTHS = dict(zip('січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня'.split(),range(1,13)))
HEADLINE_DATE = re.compile(r'на\s+(\d{1,2})\s+('+'|'.join(UA_MONTHS)+r')',re.I)
QUEUE_START = re.compile(r'(?<!\d)([1-6]\s*\.\s*[12])(?:\s*\.)?\s*[-–—:]?\s*(?=(?:(?:з|із|від)\s+)?(?:\d{1,2}[:.]\d{2}|відсут|не\s+відключ|без\s+відключ))',re.I)
INTERVAL = re.compile(r'(?<!\d)([01]?\d|2[0-4])[:.]([0-5]\d)\s*(?:[–—−-]|до)\s*([01]?\d|2[0-4])[:.]([0-5]\d)',re.I)
PUB_TS = re.compile(r'(?<!\d)(\d{2}\.\d{2}\.20\d\d)\s+(\d{1,2}:\d{2})')
PDF_LINK = re.compile(r'\.pdf(?:\?.*)?$',re.I)
BRANCH_CITY = re.compile(r'(?:ВСП\s*)?Черкаськ(?:і|их)\s+міськ(?:і|их)\s+(?:ЕМ|енергетичн(?:і|их)\s+мереж(?:і|ах))',re.I)
BRANCH_DISTRICT = re.compile(r'(?:ВСП\s*)?Черкаськ(?:і|их)\s+(?:(?:районн(?:і|их)\s+)?ЕМ|районн(?:і|их)\s+енергетичн(?:і|их)\s+мереж(?:і|ах))',re.I)
BRANCH_DISTRICT_GENERIC = re.compile(
    r'(?:ВСП\s*)?[А-ЯІЇЄҐ][А-ЯІЇЄҐа-яіїєґ\-’\' ]{2,55}районн(?:і|их)\s+(?:ЕМ|енергетичн(?:і|их)\s+мереж(?:і|ах))\s*$', re.I)
BRANCH_CITY_GENERIC = re.compile(
    r'(?:ВСП\s*)?(?P<name>[А-ЯІЇЄҐ][А-ЯІЇЄҐа-яіїєґ\-’\' ]{2,45}?)\s+міськ(?:і|их)\s+(?:ЕМ|енергетичн(?:і|их)\s+мереж(?:і|ах))\s*$', re.I)
# Keep regional city branches addressable when operator PDFs group them separately.
CITY_BRANCH_LOCALITIES = {
    'уманські': 'Умань', 'золотоніські': 'Золотоноша', 'смілянські': 'Сміла',
    'звенигородські': 'Звенигородка', 'канівські': 'Канів', 'жашківські': 'Жашків',
    'тальнівські': 'Тальне', 'монастирищенські': 'Монастирище',
    'христинівські': 'Христинівка', 'чигиринські': 'Чигирин',
    'корсунь-шевченківські': 'Корсунь-Шевченківський', 'городищенські': 'Городище',
    'кам’янські': 'Кам’янка', 'катеринопільські': 'Катеринопіль',
    'лисянські': 'Лисянка', 'маньківські': 'Маньківка', 'драбівські': 'Драбів',
    'чорнобаївські': 'Чорнобай',
}
OTHER_BRANCH = re.compile(r'(?:ВСП\s*)?[А-ЯІЇЄҐ][А-ЯІЇЄҐа-яіїєґ\-’\'\s]{3,75}(?:\sЕМ|\sфілія|енергетичні\s+мережі)\s*$',re.I)
LOCALITY = re.compile(r'^(?:с\.|село|смт\.?|селище|м\.|місто)\s+([А-ЯІЇЄҐ][\w’\'\- ]{2,58})\s*$', re.I)
# Names confirmed by Verkhovna Rada Resolution 3984-IX (19 September 2024).
# Only apply these aliases inside the Cherkasy-area district EM branch.
LOCALITY_ALIASES = {'червонаслобода':'слобода', 'первомайське':'соснове', 'іванівка':'яничі'}
# A locality often appears *inside* a PDF table row, not on its own line.
LOCALITY_IN_ROW = re.compile(
    r'(?<![\w])(?:с\.|село|смт\.?|с-ще|селище|м\.|місто)\s*'
    r'(?P<name>[А-ЯІЇЄҐ][А-ЯІЇЄҐа-яіїєґ\s\-’\']{2,53}?)'
    r'(?=\s*[:;]|\s*,\s*(?:вул(?:иця|иці)?\.?|пров(?:улок)?\.?|просп(?:ект)?\.?)|\s+(?:вул(?:иця|иці)?\.?|пров(?:улок)?\.?|просп(?:ект)?\.?))',re.I)

STREET = re.compile(r'(?<!\w)(?P<type>вул(?:иця)?\.?|пров(?:улок|\.)?|просп(?:ект)?\.?|пр-т\.?|прв\.?|б-р\.?|бульвар|узвіз)\s*',re.I)
STREET_NAME = re.compile(r'^\s*(?P<name>[^,;:]{3,85}?)\s*[,;:]?\s*(?=\d{1,4}(?:[/\-*]?\d{1,4})?\s*[а-яіїєґa-z]?\b)',re.I)
HOUSE_LIST = re.compile(r'^\s*(?P<houses>\d{1,4}(?:\s*[-/]\s*\d{1,4})?(?:\s*[- ]?\s*[а-яіїєґa-z])?(?:\s*,\s*\d{1,4}(?:\s*[-/]\s*\d{1,4})?(?:\s*[- ]?\s*[а-яіїєґa-z])?)*)',re.I)
HOUSE = re.compile(r'\d{1,4}(?:\s*[-/]\s*\d{1,4})?(?:\s*[- ]?\s*[а-яіїєґa-z])?',re.I)
# Strictly tokenize comma-separated houses. A unit ("кв 3") or the weird
# literal "223*1" found in the 2026 operator PDF does not confirm the whole
# building. Skip that token but continue reading the remaining valid houses.
HOUSE_ITEM = re.compile(
    r'^\s*(?P<number>\d{1,4}(?:\s*[-/]\s*\d{1,4}|\s*/\s*[а-яіїєґa-z])?'
    r'(?:\s*[- ]?\s*[а-яіїєґa-z])?)\s*'
    r'(?P<unit>(?:кв\.?|квартира)\s*\d+[а-яіїєґa-z]?)?\s*$',
    re.I,
)
STAR_NUMBER = re.compile(r'^\s*\d{1,4}\s*\*\s*\d{1,4}\s*$')
# One *final* valid house may be followed by the next company/section label
# without a separating comma. Do not confuse any unit qualifier with a house.
HOUSE_AT_PROSE = re.compile(
    r'^\s*(?P<number>\d{1,4}(?:\s*[-/]\s*\d{1,4}|\s*/\s*[а-яіїєґa-z])?'
    r'(?:\s*[- ]?\s*[а-яіїєґa-z])?)'
    r'(?=\s+(?!кв\.?\b|квартира\b|корпус\b|приміщення\b)[^\d\s]|\s*;)',
    re.I,
)

def parse_house_numbers(value):
    """Return only exact, whole-building tokens, without apartment guesses."""
    result = []
    value = str(value).lstrip(' \t\r\n,;:')
    for piece in value.split(','):
        part = piece.strip()
        if not part:
            continue
        if STAR_NUMBER.fullmatch(part):
            continue
        match = HOUSE_ITEM.fullmatch(part)
        if not match:
            # The last listed house sometimes directly precedes prose or
            # a company name. Preserve that exact house, then STOP.
            prefix = HOUSE_AT_PROSE.match(part)
            if prefix:
                number = normalize(prefix.group('number').replace('-', ''))
                if number:
                    result.append(number)
            break
        if match.group('unit'):
            continue
        number = normalize(match.group('number').replace('-', ''))
        if number:
            result.append(number)
    return result

LOG = logging.getLogger('svitlo')


def create_session():
    """Small bounded retries for intermittent 429/5xx; never silently accept errors."""
    session=requests.Session()
    retry=Retry(total=2, connect=2, read=2, backoff_factor=0.8,
                status_forcelist=(429,500,502,503,504),
                allowed_methods=frozenset({'GET'}),
                respect_retry_after_header=True)
    adapter=HTTPAdapter(max_retries=retry,pool_connections=4,pool_maxsize=4)
    session.mount('https://',adapter)
    return session


def fetch(session,url,binary=False):
    # Never let an unresponsive PDF or article block the entire workflow for
    # GitHub Actions' 12-minute job timeout.
    r=session.get(url,timeout=(6,17),headers={'User-Agent':'SvitloCherkasy/7.1 public schedule aggregator',
                                     'Cache-Control':'no-cache','Pragma':'no-cache'})
    r.raise_for_status()
    return r.content if binary else r.text


def normalize(s):
    s=str(s).lower().replace('’',"'").replace('ʼ',"'")
    s=re.sub(r'^(?:вул(?:иця)?\.?|пров(?:улок|\.)?|просп(?:ект)?\.?|пр-т\.?|прв\.?|б-р\.?|бульвар|узвіз)\s+','',s)
    return re.sub(r'[^\w/а-яіїєґ]+','',s,flags=re.I)


def clean_locality(s):
    s=re.sub(r'^(?:с\.|село|смт\.?|с-ще|селище|м\.|місто)\s*','',str(s).strip(),flags=re.I)
    key=normalize(s)
    return LOCALITY_ALIASES.get(key,key)



def utc_stamp(date):return date.isoformat(timespec='seconds')
def to_time(m):return f'{m//60:02d}:{m%60:02d}'

class ScheduleDateConflict(ValueError):
    """An official headline can have a typo: never silently publish it as a date."""
    def __init__(self, headline_date, published_at, url):
        self.headline_date=str(headline_date)
        self.published_at=published_at.isoformat(timespec='minutes')
        self.url=url
        super().__init__(f'Підозріла дата заголовка {self.headline_date} (публікація {self.published_at}); потрібна перевірка')


def check_schedule_date(day, pub, url):
    target=datetime.fromisoformat(day).date()
    # Operator normally publishes schedules on the same day or 1-2 days before;
    # allow three days either way for late corrections. A month typo is blocked.
    if abs((target-pub.date()).days)>3:
        raise ScheduleDateConflict(target,pub,url)
    return True


def normalize_article_clocks(text):
    """Repair common CMS clock fragmentation without touching queue IDs.

    Some edited operator articles split a two-digit hour into separate text
    nodes, so BeautifulSoup yields e.g. "1 6:00" instead of "16:00".
    Do not join the final digit of a queue label (e.g. "1.1 06:00").
    """
    text=str(text).replace('\xa0',' ').replace('−','-')
    text=re.sub(r'(?<=\d)\s*:\s*(?=\d{2}\b)', ':', text)
    # Repair split tens/units of an hour: "1 6:00" -> "16:00".
    # The left boundary excludes word characters and dots to protect queue IDs.
    text=re.sub(r'(?<![\w.])([01])\s+([0-9]):([0-5]\d)\b', r'\1\2:\3', text)
    text=re.sub(r'(?<![\w.])2\s+([0-3]):([0-5]\d)\b', r'2\1:\2', text)
    text=re.sub(r'(?<!\d)0\s+([0-9]):([0-5]\d)\b', r'0\1:\2', text)
    text=re.sub(r'(?<!\d)(\d{1,2})\s*:\s*([0-5])\s+([0-9])(?!\d)', r'\1:\2\3', text)
    text=re.sub(r'(?<!\d)0\s+0:([0-5]\d)\b', r'00:\1', text)
    text=re.sub(r'(?<!\d)0\s+1:([0-5]\d)\b', r'01:\1', text)
    return text


def parse_hourly_queue_rows(text):
    """Parse whole-queue hourly rows regardless of HTML cell/line ordering."""
    flat = re.sub(r'\s+', ' ', normalize_article_clocks(text)).strip()
    intervals = list(INTERVAL.finditer(flat))
    if not intervals:
        return None
    label_re = re.compile(
        r'(?P<nums>[1-6](?:\s*(?:,|та|і|й|&)\s*[1-6])*)\s*черг(?:а|и)?',
        re.I)
    hourly = defaultdict(list)
    seen_queues = set()
    seen_rows = set()
    for index, interval in enumerate(intervals):
        previous_end = intervals[index - 1].end() if index else max(0, interval.start() - 90)
        next_start = intervals[index + 1].start() if index + 1 < len(intervals) else min(len(flat), interval.end() + 90)
        before = flat[max(previous_end, interval.start() - 90):interval.start()]
        after = flat[interval.end():min(next_start, interval.end() + 90)]
        candidates = []
        for label in label_re.finditer(before):
            candidates.append((interval.start() - label.end(), label))
        for label in label_re.finditer(after):
            candidates.append((label.start() + interval.end() - interval.end(), label))
        if not candidates:
            continue
        # Pick the closest explicit queue label to this time range.
        distance, label = min(candidates, key=lambda item: item[0])
        if distance > 65:
            continue
        numbers = list(dict.fromkeys(int(x) for x in
                       re.findall(r'[1-6]', label.group('nums'))))
        start_hour, start_minute, end_hour, end_minute = map(int, interval.groups())
        begin = start_hour * 60 + start_minute
        finish = end_hour * 60 + end_minute
        if not 0 <= begin < finish <= 1440:
            return None
        for major in numbers:
            row_key = (major, begin, finish)
            if row_key in seen_rows:
                continue
            seen_rows.add(row_key)
            seen_queues.add(major)
            for sub in (1, 2):
                hourly[f'{major}.{sub}'].append((begin, finish))
    if len(seen_queues) < 3 or not hourly:
        return None
    result = {}
    for queue, periods in hourly.items():
        periods.sort()
        merged = []
        for start, end in periods:
            if merged and start < merged[-1][1]:
                return None
            if merged and start == merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        result[queue] = merged
    return result

def normalize_queue_id(value):
    """Normalize only explicit 1–6 dot 1–2 queue labels, tolerating CMS spacing."""
    queue = re.sub(r'\s+', '', str(value))
    return queue if queue in QUEUE else None


def parse_article(html,url,reference=None):
    soup=BeautifulSoup(html,'html.parser')
    header=soup.find('h1')
    if not header:return None
    heading=header.get_text(' ',strip=True).lower()
    if 'погодинн' not in heading or 'відключен' not in heading:return None
    date_hit=HEADLINE_DATE.search(heading)
    if not date_hit:return None
    full=normalize_article_clocks(soup.get_text(' ',strip=True))
    # Scope parsing to the article container whenever possible. Site-wide
    # navigation and related-news cards can contain other schedule headings.
    container=header.find_parent('article')
    if container is None:
        for parent in header.parents:
            classes=' '.join(parent.get('class', [])) if hasattr(parent, 'get') else ''
            if re.search(r'(?:article|news-detail|media-detail|article-content)', classes, re.I):
                container=parent
                break
    container=container or soup
    article_text=normalize_article_clocks(container.get_text(' ',strip=True))
    heading_text=header.get_text(' ',strip=True)
    heading_pos=article_text.lower().find(heading_text.lower())
    if heading_pos>=0:
        article_text=article_text[heading_pos+len(heading_text):]
    table_rows='\n'.join(row.get_text(' ',strip=True) for row in container.select('tr'))
    article_layout=normalize_article_clocks(table_rows+'\n'+container.get_text('\n',strip=True))
    layout_heading_pos=article_layout.lower().find(heading_text.lower())
    if layout_heading_pos>=0:
        article_layout=article_layout[layout_heading_pos+len(heading_text):]
    time_hit=PUB_TS.search(full)
    if time_hit:
        pub=datetime.strptime(' '.join(time_hit.groups()),'%d.%m.%Y %H:%M').replace(tzinfo=TZ)
    else:
        # CMS editors can change visible date markup while its structured
        # publication date remains authoritative. Do not infer today's date.
        raw_time=None
        for selector,attribute in [('meta[property="article:published_time"]','content'),
                                   ('meta[itemprop="datePublished"]','content'),
                                   ('time[datetime]','datetime')]:
            el=soup.select_one(selector)
            if el and el.get(attribute):
                raw_time=el.get(attribute)
                break
        try:
            pub=datetime.fromisoformat(raw_time.replace('Z','+00:00')).astimezone(TZ) if raw_time else None
        except (ValueError,TypeError):
            pub=None
        if pub is None:return None
    year=pub.year
    month=UA_MONTHS[date_hit.group(2).lower()]
    if pub.month==12 and month==1:year+=1
    if pub.month==1 and month==12:year-=1
    try:day=datetime(year,month,int(date_hit.group(1)),tzinfo=TZ).date().isoformat()
    except ValueError:return None
    check_schedule_date(day,pub,url)
    # Operator edits are separate official news posts and sometimes change
    # the wording before the queue table. A fixed introductory phrase must not
    # make an otherwise well-formed official revision unreadable.
    marker=re.search(r'(?:Години\s+відсутності\s+електропостачання|Години\s+відключень|Години\s+відсутності\s+(?:світла|електрики)|електропостачання\s+буде\s+відсутнє\s+у\s+наступні\s+години)(?:\s+по\s+(?:Черкаській\s+)?області\b[^:]{0,220})?\s*:', article_text, re.I)
    if marker:
        table_text=article_text[marker.end():]
    else:
        # Strict fallback: start at the article heading and require three
        # recognizable queues; navigation/sidebar numbers are not a plan.
        text=article_text.replace('\xa0',' ').replace('−','-')
        text=re.sub(r'(?<=\d)\s*:\s*(?=\d{2}\b)', ':', text)
        text=re.sub(r'(?<!\d)0\s+([0-9]):([0-5]\d)\b', r'0\1:\2', text)
        text=re.sub(r'(?<!\d)(\d{1,2})\s*:\s*([0-5])\s+([0-9])(?!\d)', r'\1:\2\3', text)
        heading_pos=text.lower().find(heading)
        table_text=text[heading_pos+len(heading):] if heading_pos>=0 else text
        if len({normalize_queue_id(m.group(1)) for m in QUEUE_START.finditer(table_text)} - {None}) < 3:
            return None
    body=re.split(r'Тимчасові\s+індивідуальні\s+графіки|Свою\s+чергу|Перелік\s+адрес|Чат-боти|Сторінка\s+у\s+Telegram|Відключення\s+електроенергії\s+можуть',table_text,maxsplit=1,flags=re.I)[0]
    layout_marker=re.search(
        r'(?:Години\s+відсутності\s+електропостачання|Години\s+відключень|'
        r'Години\s+відсутності\s+(?:світла|електрики)|'
        r'електропостачання\s+буде\s+відсутнє\s+у\s+наступні\s+години)'
        r'(?:\s+по\s+області\b[^:]{0,220})?\s*:',
        article_layout, re.I)
    hourly_text=article_layout[layout_marker.end():] if layout_marker else article_layout
    hourly_text=re.split(
        r'Тимчасові\s+індивідуальні\s+графіки|Свою\s+чергу|Перелік\s+адрес|Чат-боти|Сторінка\s+у\s+Telegram|'
        r'Відключення\s+електроенергії\s+можуть',
        hourly_text,maxsplit=1,flags=re.I)[0]
    hourly_queues=parse_hourly_queue_rows(hourly_text)
    if hourly_queues:
        return {'date':day,'publishedAt':pub.isoformat(timespec='minutes'),
                'source':url,'queues':hourly_queues}
    found=list(QUEUE_START.finditer(body))
    if not found:return None
    queue_ids=[normalize_queue_id(match.group(1)) for match in found]
    if any(queue is None for queue in queue_ids) or len(set(queue_ids))!=len(queue_ids):return None
    queues={}
    for i,m in enumerate(found):
        part=body[m.end():found[i+1].start() if i+1<len(found) else len(body)]
        periods=[]
        for a,am,b,bm in INTERVAL.findall(part):
            start,end=int(a)*60+int(am),int(b)*60+int(bm)
            if not 0<=start<end<=1440 or periods and periods[-1][1]>start:return None
            periods.append((start,end))
        # Explicit 'not disconnected' text means known schedule with no outages.
        explicitly_none=bool(re.search(r'не\s+відключ|без\s+відключ|відключення\s+не\s+передбач',part,re.I))
        if periods or explicitly_none:queues[queue_ids[i]]=periods
        else:return None
    return {'date':day,'publishedAt':pub.isoformat(timespec='minutes'),'source':url,'queues':queues}


def plan_fingerprint(queues):
    """Stable fingerprint of the actual forecast, not the publication timestamp.

    Operator staff may edit the *same* news article repeatedly without changing
    its displayed publication time. Cosmetic HTML edits should not create noise.
    """
    normalized = {q: [list(span) for span in queues.get(q, [])] for q in QUEUE}
    raw = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]


def compose(revisions):
    """Newest official publication is the current FULL-DAY plan.

    Omitted queues in *every* edition, including later corrections, mean no
    planned outages for those queues. Never carry deleted outages from an older
    edition into the current forecast. Revision history remains in metadata.
    """
    # News pages put the newest post first. On identical publication minutes,
    # prefer the FIRST listing item, not arbitrary alphabetic URL ordering.
    revs = [r for _, r in sorted(enumerate(revisions),
            key=lambda item: (item[1]['publishedAt'], -item[0]))]
    if not revs:
        return None
    latest = revs[-1]
    queues = {}
    for q in QUEUE:
        periods = latest['queues'].get(q, [])
        queues[q] = {'knownFrom': '00:00',
                     'off': [[to_time(start), to_time(end)] for start, end in periods]}
    return {'date': latest['date'], 'publishedAt': latest['publishedAt'],
            'source': latest['source'], 'verified': True,
            'queues': queues, 'revisions': len(revs),
            'planFingerprint': plan_fingerprint(latest['queues']),
            'noScheduledOutages': [q for q in QUEUE if q not in latest['queues']],
            'publications': [{'publishedAt': r['publishedAt'],
                              'source': r['source'], 'queues': sorted(r['queues'])}
                             for r in revs]}


def publication_fingerprint(html):
    """Hash visible article content to invalidate approvals after real edits."""
    soup=BeautifulSoup(html,'html.parser')
    node=soup.select_one('article, .article-content, .news-article, main') or soup
    content=re.sub(r'\s+', ' ',node.get_text(' ',strip=True)).strip()
    return hashlib.sha256(content.encode('utf-8')).hexdigest()[:24]


def parse_news_links(html):
    soup=BeautifulSoup(html,'html.parser');urls=[];seen_paths=set()
    for a in soup.select('a[href]'):
        txt=a.get_text(' ',strip=True).lower()
        u=urljoin(BASE,a['href'])
        parsed=urlparse(u)
        # The CMS may repeat one article with different host/query variants
        # (e.g. www and ?lang=uk). One media path is one publication.
        identity=parsed.path.rstrip('/')
        if (re.search(r'графік\s+погодинних\s+відключень', txt)
                and '/media/' in parsed.path
                and parsed.netloc.endswith('cherkasyoblenergo.com')
                and identity not in seen_paths):
            urls.append(u);seen_paths.add(identity)
    return urls


def atomic_write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(path)


def load_manual_schedule_days(wanted):
    """Load pinned, manually transcribed official posts when the website index omits them.

    A parsed official website article always takes precedence. Manual entries are
    separate from the importer output because Railway restores its durable snapshot
    before every import, replacing data/schedules.json in the worker checkout.
    """
    path = DATA / 'manual_schedule_days.json'
    if not path.exists():
        return {}
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise RuntimeError('Manual schedule file is unreadable') from error
    if not isinstance(document, dict) or document.get('schemaVersion') != 1 or not isinstance(document.get('days'), list):
        raise RuntimeError('Manual schedule file has an invalid schema')

    def clock_minutes(value):
        if value == '24:00':
            return 1440
        if not isinstance(value, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value):
            return None
        return int(value[:2]) * 60 + int(value[3:])

    result = {}
    for day in document['days']:
        if not isinstance(day, dict):
            raise RuntimeError('Manual schedule entry must be an object')
        date = day.get('date')
        if date not in wanted:
            continue
        if day.get('manualEntry') is not True or day.get('verified') is not True:
            raise RuntimeError('Manual schedule entry must be explicitly marked verified')
        source = urlparse(str(day.get('source') or ''))
        if source.scheme != 'https' or source.netloc.lower() not in {
            't.me', 'cherkasyoblenergo.com', 'www.cherkasyoblenergo.com'
        }:
            raise RuntimeError('Manual schedule source is not an official operator page')
        try:
            published = datetime.fromisoformat(str(day.get('publishedAt') or '').replace('Z', '+00:00'))
        except ValueError as error:
            raise RuntimeError('Manual schedule publication timestamp is invalid') from error
        if published.date().isoformat() != date:
            raise RuntimeError('Manual schedule timestamp does not match its date')
        queues = day.get('queues')
        if not isinstance(queues, dict) or any(q not in queues for q in QUEUE):
            raise RuntimeError('Manual schedule must contain all 12 subqueues')
        for queue in QUEUE:
            item = queues[queue]
            if not isinstance(item, dict) or clock_minutes(item.get('knownFrom', '00:00')) is None:
                raise RuntimeError('Manual schedule has an invalid knownFrom for ' + queue)
            known_from = clock_minutes(item.get('knownFrom', '00:00'))
            periods = item.get('off')
            if not isinstance(periods, list):
                raise RuntimeError('Manual schedule has invalid outage periods for ' + queue)
            previous_end = known_from
            for span in periods:
                if not isinstance(span, list) or len(span) != 2:
                    raise RuntimeError('Manual schedule has a malformed outage interval for ' + queue)
                start, end = (clock_minutes(value) for value in span)
                if start is None or end is None or start < previous_end or start >= end or end > 1440:
                    raise RuntimeError('Manual schedule has overlapping or invalid hours for ' + queue)
                previous_end = end
        if date in result:
            raise RuntimeError('Duplicate manual schedule date: ' + date)
        result[date] = day
    return result


def update_schedules(session, now=None):
    """Refresh verified plans without letting one unreadable article block others.

    A source index fetch failure is fatal. Individual article failures are kept
    for review and make any *missing* daily schedule unconfirmed; already parsed
    official schedules are still safe to publish.
    """
    now = now or datetime.now(TZ)
    # Sunday 00:00 Europe/Kyiv expires only previous Mon-Sat schedules.
    # Keep today's Sunday and the full coming Mon-Sun for weekday labels.
    monday = now.date() - timedelta(days=now.weekday())
    is_sunday = now.weekday() == 6
    cutoff = now.date() if is_sunday else monday
    wanted = {(monday + timedelta(days=i)).isoformat()
              for i in range(14 if is_sunday else 9)
              if monday + timedelta(days=i) >= cutoff}
    dest = DATA / 'schedules.json'
    try:
        old = json.loads(dest.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        old = {'days': []}
    existing = {d['date']: d for d in old.get('days', []) if d.get('date') in wanted}

    news_html = fetch(session, BASE + '/news?lang=uk')
    soup = BeautifulSoup(news_html, 'html.parser')
    other_articles = any('/media/' in a.get('href', '') for a in soup.select('a[href]'))
    page_heading = ' '.join(x.get_text(' ', strip=True) for x in soup.select('title,h1'))
    if not (other_articles or (bool(soup.find('body')) and 'новин' in page_heading.lower())):
        raise RuntimeError('Unrecognized official news index; previous data preserved')

    urls = parse_news_links(news_html)
    # The /news index can lag behind the Media Center homepage after an
    # operator publishes a same-day correction. Discover those newer
    # "Оновлено графік..." articles as a supplement, never as a replacement.
    try:
        homepage_html = fetch(session, BASE + '/?lang=uk')
        known_paths = {urlparse(item).path.rstrip('/') for item in urls}
        homepage_added = 0
        for candidate in parse_news_links(homepage_html):
            identity = urlparse(candidate).path.rstrip('/')
            if identity not in known_paths:
                urls.append(candidate)
                known_paths.add(identity)
                homepage_added += 1
        if homepage_added:
            LOG.info('Discovered %d additional schedule article(s) from official homepage',
                     homepage_added)
    except (requests.RequestException, ValueError) as error:
        # The news index remains authoritative enough to continue when the
        # optional homepage request is unavailable.
        LOG.warning('Optional homepage schedule discovery failed: %s',
                    type(error).__name__)
    # Map each listing link to its advertised date. Failure of an unrelated old
    # article should not prevent a fresh, successful check from confirming that
    # no graph is announced for today/tomorrow.
    advertised_dates = {}
    for link in soup.select('a[href]'):
        url = urljoin(BASE, link['href'])
        if urlparse(url).path.rstrip('/') not in {urlparse(item).path.rstrip('/') for item in urls}:
            continue
        match = HEADLINE_DATE.search(link.get_text(' ', strip=True))
        if not match:
            continue
        month = UA_MONTHS[match.group(2).lower()]
        year = now.year + (1 if now.month == 12 and month == 1 else -1 if now.month == 1 and month == 12 else 0)
        try:
            advertised_dates[urlparse(url).path.rstrip('/')] = datetime(year, month, int(match.group(1))).date().isoformat()
        except ValueError:
            pass
    grouped = defaultdict(list)
    review = []
    warnings = []
    for u in urls:
        try:
            html=fetch(session, u)
            fingerprint=publication_fingerprint(html)
            rev = parse_article(html, u)
            if rev and rev['date'] in wanted:
                grouped[rev['date']].append(rev)
            elif rev is None:
                visible_text=BeautifulSoup(html,'html.parser').get_text(' ',strip=True)
                published_hit=PUB_TS.search(visible_text)
                published_at=None
                if published_hit:
                    try:
                        published_at=datetime.strptime(' '.join(published_hit.groups()),'%d.%m.%Y %H:%M').replace(tzinfo=TZ).isoformat(timespec='minutes')
                    except ValueError:
                        pass
                warnings.append({'code': 'UNREADABLE_ARTICLE', 'source': u,
                                 'targetDate': advertised_dates.get(urlparse(u).path.rstrip('/')),
                                 'publishedAt': published_at,
                                 'sourceHash': fingerprint,
                                 'reason': 'Редаговану офіційну новину не вдалося розпізнати. Перевірте її години вручну; попередній підтверджений графік збережено.'})
                LOG.warning('Could not parse schedule article %s', u)
        except ScheduleDateConflict as e:
            review.append({'code': 'HEADLINE_DATE_CONFLICT', 'source': e.url,
                           'headlineDate': e.headline_date, 'publishedAt': e.published_at,
                           'reason': 'Дата графіка суттєво відрізняється від дати публікації. Потрібна ручна перевірка.'})
            LOG.warning('QUARANTINED source date mismatch %s (%s / %s)', e.url, e.headline_date, e.published_at)
        except (requests.RequestException, ValueError, RuntimeError) as e:
            warnings.append({'code': 'ARTICLE_FETCH_FAILED', 'source': u,
                             'targetDate': advertised_dates.get(urlparse(u).path.rstrip('/')),
                             'publishedAt': None,
                             'reason': 'Не вдалося отримати або прочитати публікацію.'})
            LOG.warning('Article error %s: %s', u, e)

    # A newer operator news URL may be unreadable while its earlier canonical
    # full-day schedule remains published. Recover only from that same official
    # article after strict parse_article verification, never invent hours.
    month_slugs = ('sichnya', 'lyutoho', 'bereznya', 'kvitnya', 'travnya',
                   'chervnya', 'lypnya', 'serpnya', 'veresnya', 'zhovtnya',
                   'lystopada', 'hrudnya')
    for target in (now.date(), (now + timedelta(days=1)).date()):
        iso_day = target.isoformat()
        if grouped.get(iso_day) or iso_day not in wanted:
            continue
        canonical = (f'{BASE}/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-'
                     f'{target.day}-{month_slugs[target.month - 1]}')
        if any(urlparse(u).path == urlparse(canonical).path for u in urls):
            continue
        try:
            recovered = parse_article(fetch(session, canonical), canonical)
        except (requests.RequestException, ValueError, RuntimeError) as error:
            LOG.info('Official canonical schedule unavailable for %s (%s)',
                     iso_day, type(error).__name__)
            continue
        if recovered and recovered['date'] == iso_day:
            grouped[iso_day].append(recovered)
            LOG.warning('Recovered official %s schedule from canonical article %s',
                        iso_day, canonical)

    # Never claim that an absent graph means power is planned all day while
    # an official publication is unresolved. Publishing a *verified* other
    # day's graph is nevertheless safe and useful.
    # One date may have both its original article and a later correction.
    # A successfully parsed newer edition supersedes older unreadable copies.
    latest_parsed = {
        day: max(revs, key=lambda item: item.get('publishedAt', ''))['publishedAt']
        for day, revs in grouped.items() if revs
    }
    warnings = [
        issue for issue in warnings
        if not (issue.get('targetDate') in latest_parsed
                and issue.get('publishedAt')
                and issue['publishedAt'] <= latest_parsed[issue['targetDate']])
    ]
    # Keep one attention card per target date, preferring the newest known
    # publication. Distinct articles for one date must not create duplicate cards.
    by_target = {}
    for issue in warnings:
        key = issue.get('targetDate') or issue.get('source')
        current = by_target.get(key)
        rank = (bool(issue.get('publishedAt')), issue.get('publishedAt') or '',
                issue.get('code') == 'UNREADABLE_ARTICLE')
        current_rank = ((bool(current.get('publishedAt')), current.get('publishedAt') or '',
                         current.get('code') == 'UNREADABLE_ARTICLE') if current else None)
        if current is None or rank > current_rank:
            by_target[key] = issue
    warnings = list(by_target.values())

    risk_dates = {now.date().isoformat(), (now.date()+timedelta(days=1)).isoformat()}
    # An impossible headline/publication date is a deeper integrity issue:
    # keep conservative behavior for both dates until staff resolve it.
    unresolved_dates = set(risk_dates) if review else set()
    for issue in warnings:
        target = issue.get('targetDate')
        if target is None:
            unresolved_dates.update(risk_dates)
        elif target in risk_dates:
            unresolved_dates.add(target)
    # reviewPending remains the audit flag. The UI uses date-scoped warnings;
    # a failure for an unrelated older date cannot invalidate today's plan.
    pending = bool(review or unresolved_dates)
    changed = []
    for day, revs in grouped.items():
        latest = compose(revs)
        prev = existing.get(day)
        # A newer previously verified edition must not be rolled back if an
        # earlier article is temporarily the only one visible in the news list.
        if prev and not prev.get('manualReview') and prev.get('publishedAt', '') > latest['publishedAt']:
            continue
        if prev:
            diffs = [q for q in QUEUE if prev.get('queues', {}).get(q, {}) != latest['queues'].get(q, {})]
            # Same URL and same publication minute may contain different hours!
            # Keep lastChecked heartbeat for no-op checks, but publish a true edit.
            if not diffs and prev.get('publishedAt') == latest['publishedAt'] and prev.get('source') == latest['source'] and not prev.get('manualReview'):
                continue
            if diffs:
                changed.append({'date': day, 'publishedAt': latest['publishedAt'],
                                'detectedAt': utc_stamp(now),
                                'revisionId': latest['planFingerprint'],
                                'source': latest['source'], 'queues': diffs})
        existing[day] = latest

    # Preserve manually transcribed official posts if the operator's website
    # does not list them yet. Once a parseable official article appears, it wins.
    for manual_date, manual_day in load_manual_schedule_days(wanted).items():
        if manual_date not in grouped:
            existing[manual_date] = manual_day
            LOG.info('Applied pinned official manual schedule for %s', manual_date)

    old_changes = [x for x in old.get('changes', [])
                   if isinstance(x, dict) and isinstance(x.get('date'), str)
                   and x['date'] >= cutoff.isoformat()]
    keys = {(x.get('date'), x.get('revisionId') or x.get('publishedAt')) for x in old_changes}
    for change in changed:
        identity = (change['date'], change['revisionId'])
        if identity not in keys:
            old_changes.append(change)
            keys.add(identity)

    # Explicit daily certainty for the PWA. Absence of a publication is only
    # meaningful for dates actually included in the successful official check,
    # and never for a date with a currently unresolved article.
    confirmed_no_plan = [d for d in sorted(risk_dates) if d not in existing
                         and d not in unresolved_dates]
    result = {'schemaVersion': 3, 'lastChecked': utc_stamp(now),
              'reviewPending': pending, 'unresolvedDates': sorted(unresolved_dates),
              'confirmedNoScheduleDates': confirmed_no_plan,
              'source': BASE + '/news',
              'days': [existing[k] for k in sorted(existing)],
              'changes': old_changes[-100:]}
    # Commit order is important: schedule must be published even when the
    # diagnostics for another publication are nonempty.
    atomic_write(dest, result)
    atomic_write(DATA / 'source_review.json',
                 {'schemaVersion': 1, 'lastChecked': utc_stamp(now),
                  'rejectedCount': len(review),
                  'warningCount': len(warnings),
                  'items': (review + warnings)[:50]})
    published = sorted(grouped.keys())
    LOG.info('Schedule import: %d parsed days, %d warnings, %d date conflicts, published through %s',
             len(published), len(warnings), len(review), max(existing, default='none'))
    if pending:
        LOG.warning('Source requires review; missing-day forecasts are unconfirmed')
    return result


def parse_pdf_links(html):
    soup=BeautifulSoup(html,'html.parser')
    result=[]
    for a in soup.select('a[href]'):
        u=urljoin(BASE,a['href'])
        if PDF_LINK.search(u) and urlparse(u).netloc.endswith('cherkasyoblenergo.com') and u not in result:result.append(u)
    return result


def labeled_pdf_links(html):
    """Read labels such as '1 черга, І підчерга' and '1.1' around PDF anchors."""
    soup=BeautifulSoup(html,'html.parser')
    mapping={}
    for a in soup.select('a[href]'):
        url=urljoin(BASE,a['href'])
        if not PDF_LINK.search(url) or not urlparse(url).netloc.endswith('cherkasyoblenergo.com'):continue
        for node in (a,a.parent,a.parent.parent if a.parent else None,a.parent.parent.parent if a.parent and a.parent.parent else None):
            if node is None:continue
            value=node.get_text(' ',strip=True)
            hits=re.findall(r'(?<!\d)([1-6]\.[12])(?!\d)',value)
            if len(set(hits))==1:q=hits[0]
            else:
                m=re.search(r'([1-6])\s*черга\s*,?\s*(I{1,2}|І{1,2}|перш[а-я]+|друг[а-я]+)\s*підчерга',value,re.I)
                if not m:continue
                roman=m.group(2).upper().replace('І','I')
                q=f"{m.group(1)}.{2 if roman.startswith('II') or roman.lower().startswith('друг') else 1}"
            if q in mapping and mapping[q]!=url:continue
            mapping[q]=url
            break
    return {q:mapping[q] for q in QUEUE if q in mapping}


def street_entries(text):
    text=text.replace('\u00ad','').replace('\xa0',' ')
    text=re.sub(r'\s+',' ',text)
    tokens=list(STREET.finditer(text))
    found=[]
    for i,t in enumerate(tokens):
        # Do NOT cap at 500 characters: official Oct-2026 Cherkasy PDF page
        # 18 lists 100+ houses on Narbutivska and Nadpilna after a SINGLE
        # street marker. The old bound silently discarded later houses.
        # The NEXT explicit street marker is the safe semantic boundary.
        chunk=text[t.end():tokens[i+1].start() if i+1<len(tokens) else len(text)]
        match=STREET_NAME.match(chunk)
        if not match:continue
        display=match.group('name').strip(' ,.:-')
        if len(display)<3 or len(display)>55 or not re.search(r'[а-яіїєґa-z]',display,re.I):continue
        houses=parse_house_numbers(chunk[match.end():])
        if not houses:continue
        kindraw=t.group('type').lower()
        kind='провулок' if kindraw.startswith(('пров','прв')) else 'проспект' if kindraw.startswith(('просп','пр-т')) else 'бульвар' if kindraw.startswith(('б-р','буль')) else 'узвіз' if kindraw.startswith('узв') else 'вулиця'
        for house in houses:
            found.append((kind,normalize(display),house,display))
    return found



def street_house_lists(text):
    """Parse operator's 'Вулиці: Благовісна,244,270, В.Чорновола,7' format.
    This representation has no 'вул.' prefix on each street.
    """
    found=[]
    for marker in re.finditer(r'Вулиці\s*:',text,re.I):
        # Each marker is followed by a named-street-and-number series.
        part=text[marker.end(): marker.end()+2500]
        # Bound at the next enterprise/branch descriptor if possible.
        part=re.split(r'\b(?:ТОВ|ПП|ФОП|КП)\s+[«"А-Я]',part,maxsplit=1)[0]
        streets=list(re.finditer(r'(?:(?<=,)|(?<=:)|^)\s*([А-ЯІЇЄҐ][^\d,;:]{2,55}?)\s*,\s*(?=\d{1,4})',part,re.I))
        for i,m in enumerate(streets):
            name=m.group(1).strip(' ,.:-')
            if not name or len(name)>55:continue
            end=streets[i+1].start() if i+1<len(streets) else min(len(part),m.end()+1200)
            houses=parse_house_numbers(part[m.end():end])
            if not houses:continue
            kind='вулиця'
            clean=normalize(name)
            if not clean or not re.search(r'[а-яіїєґa-z]',name,re.I):continue
            for house in houses:
                found.append((kind,clean,house,name))
    return found


def street_only_entries(text):
    """Extract explicit street names, including comma-delimited continuations.

    Operator PDFs commonly write "вул. Лісова, Польова, Соборна" with only
    the first street prefixed by "вул.". The previous parser indexed only
    Лісова, which silently discarded the other two streets in every locality.
    This extracts *street-level hints* only, never assigns house numbers.
    """
    found = []
    clean = re.sub(r'\s+', ' ', text.replace('\u00ad', '').replace('\xa0', ' '))
    markers = list(STREET.finditer(clean))
    for i, marker in enumerate(markers):
        end = min(len(clean),
                  markers[i + 1].start() if i + 1 < len(markers) else len(clean))
        chunk = clean[marker.end():end]
        # Some PDF cells join a street list with company names or a second
        # locality. Do not mistake those unrelated fragments for streets.
        chunk = re.split(
            r'\b(?:ТОВ|ФОП|ПРАТ|ПрАТ|КП|ПП|ВСП|філія|Населення|'
            r'Приватні\s+підприємства)\b',
            chunk, maxsplit=1, flags=re.I
        )[0]
        kindraw = marker.group('type').lower()
        kind = ('провулок' if kindraw.startswith(('пров', 'прв')) else
                'проспект' if kindraw.startswith(('просп', 'пр-т')) else
                'бульвар' if kindraw.startswith(('б-р', 'буль')) else
                'узвіз' if kindraw.startswith('узв') else 'вулиця')
        for part in re.split(r'[,;:]', chunk)[:150]:
            candidate = part.strip(' .–-')
            # Only a final isolated number is a house number. Preserve
            # actual numbered names, e.g. "50 років Перемоги".
            candidate = re.sub(
                r'(?<!^)\s+\d{1,4}(?:/\d+)?[а-яіїєґa-z]?$', '',
                candidate, flags=re.I).strip(' .–-')
            if not 3 <= len(candidate) <= 58:
                continue
            if re.search(r'\b(?:ТОВ|ФОП|АТ|КП|ПП|ПРАТ|будинок|будинки)\b',
                         candidate, re.I):
                continue
            if re.match(r'^\d+\s+(?!років|січня|лютого|березня|квітня|травня|червня|липня|серпня|вересня|жовтня|листопада|грудня)', candidate, re.I):
                continue
            # Reject address numbers and ambiguous prose, not geographic
            # labels. Comma-separated ordinary names stay discoverable.
            if not re.search(r'[А-ЯІЇЄҐа-яіїєґ]', candidate):
                continue
            label = normalize(candidate)
            if label:
                found.append((kind, label, candidate))
    # Deduplicate deterministicly in source order.
    return list(dict.fromkeys(found))


def extract_city_streets(text):return street_entries(text)



def join_wrapped_branch_headings(lines):
    """PDF table cells may wrap the branch's name across 2-3 lines.

    Without joining them, the district branch is never activated, so the
    importer silently loses entire villages while the city still looks valid.
    """
    output=[]
    i=0
    while i<len(lines):
        line=lines[i].strip()
        for width in (3,2):
            if i+width>len(lines):
                continue
            parts=[s.strip() for s in lines[i:i+width]]
            if not all(parts):
                continue
            combined=' '.join(parts)
            if BRANCH_CITY.fullmatch(combined) or BRANCH_DISTRICT.fullmatch(combined):
                line=combined
                i+=width-1
                break
        output.append(line)
        i+=1
    return output


def extract_sections(pdf):
    """Read rows in PDF table order, separated by utility branch and village.

    Official tables use both standalone and inline locality headings. A street
    without house numbers is indexed separately as a *hint*, never an exact
    verified house match. This prevents accidentally mapping a whole village
    to a single queue or mixing the city and district branches.
    """
    import fitz
    doc=fitz.open(stream=pdf,filetype='pdf')
    sections=defaultdict(list)
    branch=None
    locality=None
    for page in doc:
        for raw in join_wrapped_branch_headings(page.get_text('text',sort=True).splitlines()):
            line=raw.strip()
            if not line:continue
            # A branch marker is a table-cell heading, not a company in a row.
            if BRANCH_CITY.fullmatch(line):
                branch='city';locality='Черкаси';continue
            if BRANCH_DISTRICT.fullmatch(line) or BRANCH_DISTRICT_GENERIC.fullmatch(line):
                branch='district';locality=None;continue
            city_branch=BRANCH_CITY_GENERIC.fullmatch(line)
            if city_branch:
                branch='district'
                branch_name=normalize(city_branch.group('name'))
                locality=CITY_BRANCH_LOCALITIES.get(branch_name, city_branch.group('name').strip())
                continue
            if OTHER_BRANCH.fullmatch(line):
                # The public app currently indexes Cherkasy city and the
                # existing Cherkasy district only. Other utility branches
                # (including Uman, Zhashkiv, Monastyryshche and Khrystynivka)
                # must never leak into this catalogue.
                branch=None;locality=None;continue
            if branch=='city':
                sections['Черкаси'].append(line)
                continue
            if branch!='district':continue
            lone=LOCALITY.fullmatch(line)
            if lone:
                locality=lone.group(1).strip()
                continue
            # Split a long PDF row containing several villages; only text
            # after the explicit village marker is allocated to that village.
            # The personal initial "М." in "вул.М.Залізняка" is NOT
            # the town prefix "м.". Previously this created fake towns and
            # silently moved entire groups of Sloboda streets into them.
            markers=[
                m for m in LOCALITY_IN_ROW.finditer(line)
                if not re.search(
                    r'(?:вул(?:иця)?|пров(?:улок)?|прв|просп(?:ект)?|пр-т|б-р|бульвар)\.?\s*$',
                    line[:m.start()], re.I
                )
            ]
            if markers:
                if locality and line[:markers[0].start()].strip():
                    sections[locality].append(line[:markers[0].start()])
                for i,m in enumerate(markers):
                    locality=m.group('name').strip()
                    part=line[m.end():markers[i+1].start() if i+1<len(markers) else len(line)].lstrip(' :;,')
                    if part:sections[locality].append(part)
            elif locality:
                sections[locality].append(line)
    return {k:'\n'.join(v) for k,v in sections.items() if v}


def extract_city_section(pdf):return extract_sections(pdf).get('Черкаси','')



def preserve_street_catalogue(result, previous, historical):
    """A partial PDF parse must never erase known street *names*.

    Earlier documents can suggest a street exists, not certify its queue today.
    Keep such entries visible in the current import with explicit archival
    provenance. Only this run's fully parsed official PDFs may set live queues.
    """
    def valid_hints(values):
        return sorted({x for x in values if isinstance(x, str) and x in QUEUE}) if isinstance(values, list) else []

    def preserve(target, *sources):
        target_streets = target.setdefault('streets', {})
        confirmed = set(target_streets)
        assigned = target.setdefault('streetQueues', {})
        archived = set()
        archive_hints = {}
        for source in sources:
            if not isinstance(source, dict):
                continue
            past_streets = source.get('streets', {})
            if not isinstance(past_streets, dict):
                continue
            for street, label in past_streets.items():
                if not isinstance(street, str) or not isinstance(label, str):
                    continue
                if street in confirmed:
                    continue
                if street not in target_streets:
                    target_streets[street] = label
                archived.add(street)
                hints = valid_hints(source.get('archivedStreetQueues', {}).get(street, []))
                if not hints:
                    hints = valid_hints(source.get('streetQueues', {}).get(street, []))
                if hints:
                    archive_hints.setdefault(street, set()).update(hints)
        if archived:
            reported = set()
            for source in sources:
                if isinstance(source, dict):
                    reported.update(key for key in source.get('reportedStreetNames', [])
                                    if isinstance(key, str) and key in archived)
            if reported:
                target['reportedStreetNames'] = sorted(reported)
            target['archiveOnlyStreets'] = sorted(archived)
            target['archivedStreetQueues'] = {
                key: sorted(archive_hints[key]) for key in sorted(archive_hints)
            }
        return len(archived)

    older = previous if isinstance(previous, dict) else {}
    seed = historical if isinstance(historical, dict) else {}
    archived_count = preserve(result, older, seed)
    places = result.setdefault('localities', {})
    previous_places = older.get('localities', {})
    seed_places = seed.get('localities', {})
    previous_places = previous_places if isinstance(previous_places, dict) else {}
    seed_places = seed_places if isinstance(seed_places, dict) else {}
    # Remove fake localities produced by older "М." abbreviation parsing.
    invalid_towns={'леонтовича','залізняка'}
    for fake in invalid_towns:
        places.pop(fake, None)
    for town in sorted(set(places) | set(previous_places) | set(seed_places)):
        if town in invalid_towns:
            continue
        current = places.setdefault(town, {'keys': {}, 'streets': {}, 'streetQueues': {}})
        older_town = previous_places.get(town, {})
        seeded_town = seed_places.get(town, {})
        if not current.get('label'):
            current['label'] = (older_town.get('label') if isinstance(older_town, dict) else None) or (
                seeded_town.get('label') if isinstance(seeded_town, dict) else None) or town
        archived_count += preserve(current, older_town, seeded_town)
    result['stats']['archivedStreetOnly'] = archived_count
    return result



def pdf_source_metadata(raw, expected_queue):
    """Audit the *actual* PDF, not the HTML link label alone.

    A changed PDF must never be accepted under the wrong subqueue. Filenames
    vary, therefore prefer the text of the document's first page.
    """
    import fitz
    document = fitz.open(stream=raw, filetype='pdf')
    try:
        if not len(document):
            raise RuntimeError('Empty official PDF')
        title = document[0].get_text('text', sort=True)[:3500]
        pages = len(document)
    finally:
        closer = getattr(document, 'close', None)
        if callable(closer):
            closer()
    match = re.search(
        r'(?<!\d)([1-6])\s*черга\s*[,.;:]?\s*'
        r'(ІІ|І|II|I)\s*підчерга',
        title, re.I)
    title_queue = None
    if match:
        roman = match.group(2).upper().replace('І', 'I')
        title_queue = f'{match.group(1)}.{2 if roman == "II" else 1}'
        if title_queue != expected_queue:
            raise RuntimeError(
                f'Official PDF header says {title_queue}, '
                f'but the website lists it as {expected_queue}')
    return {'url': None, 'sha256': hashlib.sha256(raw).hexdigest(),
            'pages': pages, 'verifiedPdfTitleQueue': title_queue}


def address_audit(index, sources, previous=None, now=None):
    """An independent, compact QUALITY report, never a second queue source.

    The report is diagnostics. No unconfirmed streets/houses are added to
    the public PWA index, and its existence cannot certify grid topology.
    """
    previous = previous or {}
    now = now or datetime.now(TZ)
    city = index.get('keys', {})
    locations = {'черкаси': index, **index.get('localities', {})}
    conflicts = []
    q_counts = {q: {'houses': 0, 'streetHints': 0} for q in QUEUE}
    for locality, row in locations.items():
        for key, values in row.get('keys', {}).items():
            confirmed = set(values)
            for queue in confirmed:
                if queue in q_counts:
                    q_counts[queue]['houses'] += 1
            if len(confirmed) > 1:
                conflicts.append({'locality': locality, 'streetHouse': key,
                                  'queues': sorted(confirmed)})
        for values in row.get('streetQueues', {}).values():
            for queue in set(values):
                if queue in q_counts:
                    q_counts[queue]['streetHints'] += 1

    by_locality = {}
    for locality, row in sorted(locations.items()):
        by_locality[locality] = {
            'name': row.get('label', 'Черкаси' if locality == 'черкаси' else locality),
            'indexedHouses': len(row.get('keys', {})),
            'operatorStreets': len(row.get('streetQueues', {})),
            'discoveredStreetNames': len(row.get('streets', {})),
            'conflictedHouses': sum(1 for e in conflicts if e['locality'] == locality)
        }
    oldcity = set(previous.get('keys', {}))
    cityset = set(city)
    files = sorted(sources, key=lambda r: (int(r['queue'][0]), r['queue'][2]))
    if {s['queue'] for s in files} != set(QUEUE):
        raise RuntimeError('PDF provenance audit lacks one or more subqueues')
    return {
        'schemaVersion': 1,
        'checkedAt': utc_stamp(now),
        'effectiveSource': BASE + '/perelik-gpv?lang=uk',
        'expectedPdfCount': 12,
        'verifiedPdfCount': len(files),
        'sourceFiles': files,
        'totals': {
            'indexedCityHouseKeys': len(city),
            'indexedDistrictHouseKeys': sum(len(v.get('keys',{}))
                                            for v in index.get('localities',{}).values()),
            'conflictedHouseKeys': len(conflicts),
            'operatorStreetEntries': sum(len(row.get('streetQueues', {}))
                                         for row in locations.values()),
            'knownLocalities': len(index.get('localities', {})),
            'newCityHouseKeysSincePrevious': len(cityset - oldcity),
            'missingCityHouseKeysSincePrevious': len(oldcity - cityset)
        },
        'queues': q_counts,
        'localities': by_locality,
        # Previously included numbers are NOT carried as confirmed when the
        # fresh official PDF parser no longer corroborates them. Review exact
        # removed keys separately, preserving their old queue for comparison.
        'removedHouseKeysForReview': [
            {'key': key, 'previousQueues': sorted(previous['keys'][key])}
            for key in sorted(oldcity - cityset)[:200]
        ],
        # Only samples, not a claim these represent errors: in the official
        # network the same building can appear on several feeding lines.
        'multipleQueueExamples': conflicts[:80]
    }

def update_addresses(session,now=None):
    now=now or datetime.now(TZ)
    html=fetch(session,BASE+'/perelik-gpv?lang=uk')
    urls=labeled_pdf_links(html)
    if len(urls)!=12:
        raise RuntimeError(f'Only {len(urls)} unambiguously labeled queue PDF links; refusing to guess queue order')
    collected=defaultdict(lambda:defaultdict(set));street_labels=defaultdict(dict);street_q=defaultdict(lambda:defaultdict(set));town_labels={}
    try:
        previous_scope=json.loads((DATA / 'addresses.json').read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        previous_scope={}
    allowed_localities=set(previous_scope.get('localities', {}))

    errors=[];source_files=[]
    for queue,url in urls.items():
        try:
            raw=fetch(session,url,True)
            if not raw.startswith(b'%PDF'):raise ValueError('Not a PDF')
            metadata=pdf_source_metadata(raw,queue)
            sections=extract_sections(raw)
            # In the current period local Cherkasy EM / city EM are in the
            # first half of each queue. Do not demand sections in *.2 PDFs,
            # whose tables contain other branches of the same operator.
            if queue.endswith('.1') and not sections:
                raise RuntimeError('Current PDF yielded zero city/district sections')
            meta={'queue':queue, **metadata,'url':url,
                  'cityHouseMentions':0,'districtHouseMentions':0,
                  'cityStreetMentions':0,'districtStreetMentions':0,
                  'localities':len(sections)}
            for town,content in sections.items():
                key=clean_locality(town)
                if allowed_localities and key != clean_locality('Черкаси') and key not in allowed_localities:
                    continue
                # Old operator PDFs abbreviate these names or retain
                # obsolete spellings. Keep the same internal key for saved
                # addresses while displaying the contemporary village name.
                display_names={'вканівці':'Великі Канівці',
                               'хрестителево':'Хрестителеве'}
                town_labels.setdefault(key, display_names.get(key,town.strip()))
                # Numbered addresses and street-wide listings are distinct:
                # street-wide listings are NOT proof for a specific house.
                houses=street_entries(content)+street_house_lists(content)
                names=street_only_entries(content)
                which='city' if key == clean_locality('Черкаси') else 'district'
                meta[which+'HouseMentions']+=len(houses)
                meta[which+'StreetMentions']+=len(names)
                meta[which+'SpecialNotationsForReview']=meta.get(which+'SpecialNotationsForReview',0)+len(
                    re.findall(r'\b\d{1,4}\s*\*\s*\d{1,4}\b|'
                               r'\b\d{1,4}(?:/\d{1,4})?\s*кв\.?\s*\d+',content,re.I))
                for kind,street,house,label in houses:
                    if not street or not house:continue
                    collected[key][f'{kind}|{street}|{house}'].add(queue)
                    street_labels[key][f'{kind}|{street}']=f'{kind.capitalize()} {label}'
                for kind,street,label in names:
                    street_q[key][f'{kind}|{street}'].add(queue)
                    street_labels[key].setdefault(f'{kind}|{street}',f'{kind.capitalize()} {label}')
            source_files.append(meta)
            LOG.info('%s: %s localities parsed, %s city house mentions, %s district street hints',
                     queue,len(sections),meta['cityHouseMentions'],meta['districtStreetMentions'])
        except Exception as e:
            errors.append(f'{queue}: {e}')

    if errors:raise RuntimeError('Incomplete official PDF import: '+'; '.join(errors))
    if not collected and not street_q:raise RuntimeError('No address or street records in PDFs')
    keycity=clean_locality('Черкаси')
    towns={k:{'keys':{a:sorted(v) for a,v in sorted(collected.get(k,{}).items())},'streets':street_labels[k], 'label':town_labels.get(k,k), 'streetQueues':{x:sorted(v) for x,v in street_q.get(k,{}).items()}} for k in set(street_labels)|set(collected)|set(street_q) if k!=keycity}
    if not towns:
        raise RuntimeError('Village index is empty after parsing all 12 PDFs; refusing to publish broken search')
    city=collected.get(keycity,{})
    result={'schemaVersion':3,'updatedAt':utc_stamp(now),'source':BASE+'/perelik-gpv?lang=uk',
            'keys':{a:sorted(v) for a,v in sorted(city.items())},'streets':street_labels.get(keycity,{}),'streetQueues':{x:sorted(v) for x,v in street_q.get(keycity,{}).items()},
            'localities':towns,'stats':{'city':len(city),'villages':len(towns),'total':sum(len(v) for v in collected.values()),'streetOnly':sum(len(v) for v in street_q.values())}}
    # A PDF format change can silently drop most records while still looking
    # syntactically valid. Quarantine catastrophic regressions instead of
    # replacing yesterday's correct address database with a broken parser run.
    current_file = DATA / 'addresses.json'
    try:
        previous = json.loads(current_file.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        previous = {}
    previous_city = len(previous.get('keys', {}))
    previous_towns = len(previous.get('localities', {}))
    if previous_city >= 100 and len(city) < previous_city * .55:
        raise RuntimeError(f'Address import quarantine: city house records dropped from {previous_city} to {len(city)}')
    if previous_towns >= 10 and len(towns) < previous_towns * .55:
        raise RuntimeError(f'Address import quarantine: localities dropped from {previous_towns} to {len(towns)}')
    try:
        historical = json.loads((DATA / 'published_street_fallback.json').read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        historical = {}
    preserve_street_catalogue(result, previous, historical)
    LOG.info('Address catalogue: %d current streets and %d archived-only labels',
             sum(len(loc.get('streetQueues', {})) for loc in result['localities'].values()),
             result['stats']['archivedStreetOnly'])
    # Publish index and its evidence report only after all 12 PDFs were
    # fetched, validated and passed the existing catastrophic-drop guard.
    audit=address_audit(result,source_files,previous,now)
    atomic_write(DATA / 'address_audit.json',audit)
    atomic_write(current_file,result)
    return result




# Conservative extraction of official emergency bulletins. A bulletin is NOT
# evidence that a particular house lost power, only that the operator published
# an emergency restriction notice. Inactive/ambiguous bulletins never trigger
# "active emergency" push messages.
EMERGENCY_TITLE = re.compile(r'(?:екстрен|аварійн)\w*\s+(?:графік\w*\s+)?(?:відключен|вимкнен|знеструмлен)\w*|графік\w*\s+аварійн\w*\s+(?:відключен|вимкнен|знеструмлен)\w*|(?:графік\w*\s+)?(?:відключен|вимкнен|знеструмлен)\w*\s+(?:за\s+)?аварійн\w*',re.I)
CANCEL_TITLE = re.compile(r'скасув\w*|скасован\w*|припинен\w*|завершен\w*|відмін\w*|відновлен\w*|знято\s+обмеженн\w*',re.I)
ACTIVE_TITLE = re.compile(r'запроваджен|введен|діють|діятимуть|застосовують|застосован\w*|почал[ио]|розпочат',re.I)

def emergency_link_candidates(html):
    """Inspect the newest official media articles by their own H1, not link labels.

    The CMS sometimes shortens or decorates listing labels. Filtering only the
    anchor text can hide a genuine emergency article before its page is parsed.
    """
    soup=BeautifulSoup(html,'html.parser');links=[]
    for a in soup.select('a[href]'):
        url=urljoin(BASE,a['href'])
        if ('/media/' in url
                and urlparse(url).netloc in ('cherkasyoblenergo.com','www.cherkasyoblenergo.com')
                and url not in links):
            links.append(url)
    return links[:40]

def parse_emergency_article(html,url,now=None):
    soup=BeautifulSoup(html,'html.parser');h=soup.find('h1')
    if not h:return None
    title=h.get_text(' ',strip=True)
    if not EMERGENCY_TITLE.search(title):return None
    full=soup.get_text(' ',strip=True).replace('\xa0',' ')
    # The operator CMS can split the clock around a nested span (e.g. "8 : 55").
    full=re.sub(r'(?<=\d)\s*:\s*(?=\d{2}\b)',':',full)
    full=re.sub(r'(?<!\d)0\s+([0-9]):([0-5]\d)\b',r'0\1:\2',full)
    m=PUB_TS.search(full)
    if not m:return None
    published=datetime.strptime(' '.join(m.groups()),'%d.%m.%Y %H:%M').replace(tzinfo=TZ)
    now=now or datetime.now(TZ)
    if published>now+timedelta(minutes=10) or published<now-timedelta(days=2):return None
    state='ended' if CANCEL_TITLE.search(title) else 'active' if ACTIVE_TITLE.search(title) else 'notice'
    return {'id':url,'title':title[:170],'publishedAt':published.isoformat(timespec='minutes'),
            'source':url,'status':state,'scope':'region','queues':[]}

def update_emergency(session,now=None):
    now=now or datetime.now(TZ)
    out=DATA/'emergency.json'
    try:old=json.loads(out.read_text('utf8'))
    except (ValueError,FileNotFoundError):old={'events':[]}
    listing=fetch(session,BASE+'/media')
    entries=[]
    # Explicitly retain the current operator bulletin supplied and verified by the project owner.
    # Keep it in the normal freshness window so it cannot resurrect old alerts.
    seed_urls=[
        # Current article URL supplied by the operator; the CMS appends numeric
        # suffixes when the same bulletin is republished or edited.
        'https://www.cherkasyoblenergo.com/media/po-cherkaskiy-oblasti-zastosovani-hrafiky-avariynykh-vidklyuchen-hav-8?lang=uk',
        # Keep the original canonical slug as a compatibility fallback.
        'https://www.cherkasyoblenergo.com/media/po-cherkaskiy-oblasti-zastosovani-hrafiky-avariynykh-vidklyuchen-hav?lang=uk',
    ]
    candidates=list(dict.fromkeys(seed_urls + emergency_link_candidates(listing)))
    for url in candidates[:40]:
        try:
            event=parse_emergency_article(fetch(session,url),url,now)
            if event:entries.append(event)
        except (requests.RequestException,ValueError) as e:LOG.warning('Emergency article failed %s: %s',url,e)
    # Keep recent bulletins only, never treat source unavailability as 'all clear'.
    # The same CMS bulletin can appear under several URL aliases (including a
    # numbered edit slug). Deduplicate by its normalized title and publication
    # timestamp so one operator notice cannot fan out as multiple alerts.
    def bulletin_key(item):
        title=normalize(item.get('title',''))
        stamp=item.get('publishedAt','')
        return (title,stamp) if title and stamp else ('id',item.get('id'))
    events={bulletin_key(item):item for item in old.get('events',[]) if item.get('id') and
            item.get('publishedAt','') >= (now-timedelta(hours=48)).isoformat(timespec='minutes')}
    events.update({bulletin_key(e):e for e in entries})
    result={'schemaVersion':1,'lastChecked':now.isoformat(timespec='seconds'),
            'source':BASE+'/media','events':sorted(events.values(),key=lambda x:x['publishedAt'],reverse=True)[:30]}
    atomic_write(out,result)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--schedules-only',action='store_true')
    parser.add_argument('--addresses-only',action='store_true')
    parser.add_argument('--emergency-only',action='store_true')
    args=parser.parse_args()
    if sum((args.schedules_only,args.addresses_only,args.emergency_only))>1:
        parser.error('Вкажіть тільки один режим імпорту')
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    session=create_session();failed=[]
    if not (args.addresses_only or args.emergency_only):
        try:update_schedules(session)
        except Exception as e:LOG.exception('schedule update failed');failed.append('schedules '+str(e))
    if not (args.schedules_only or args.emergency_only):
        try:update_addresses(session)
        except Exception as e:LOG.exception('addresses update failed');failed.append('addresses '+str(e))
    if args.emergency_only or not (args.schedules_only or args.addresses_only):
        try:update_emergency(session)
        except Exception as e:LOG.exception('emergency import failed');failed.append('emergency '+str(e))
    if failed:raise SystemExit(' | '.join(failed))

if __name__=='__main__':main()
