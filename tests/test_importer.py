import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.update_data import (parse_article,parse_news_links,compose,extract_city_streets,parse_pdf_links,normalize,labeled_pdf_links)

Q=[f'{i}.{j}' for i in range(1,7) for j in (1,2)]

def html(date='10 жовтня',ts='09.10.2026 20:10',ranges=None):
    ranges=ranges or {q:'08:00 - 10:00, 20:00 - 22:00' for q in Q}
    return '<html><body><span>'+ts+'</span><h1>Графік погодинних відключень (ГПВ) на '+date+'</h1><div>Години відсутності електропостачання:</div>' + ''.join(f'<p>{q} {ranges[q]}</p>' for q in ranges)+'<p>Свою чергу можна дізнатися в чат-ботах</p></body></html>'

def test_article_full_and_date():
    r=parse_article(html(),'https://www.cherkasyoblenergo.com/media/ok',None)
    assert r['date']=='2026-10-10'
    assert r['publishedAt']=='2026-10-09T20:10+03:00'
    assert len(r['queues'])==12
    assert r['queues']['1.1']==[(480,600),(1200,1320)]

def test_partial_article_implies_no_planned_outages_for_omitted_queue():
    r=parse_article(html(ranges={q:'08:00 - 10:00' for q in Q[:-1]}),'https://www.cherkasyoblenergo.com/media/ok',None)
    assert len(r["queues"])==11
    c=compose([r])
    assert c["queues"]["6.2"]["knownFrom"]=="00:00"
    assert c["queues"]["6.2"]["off"]==[]
    assert c["queues"]["6.1"]["knownFrom"]=="00:00"


def test_split_minute_digit_does_not_drop_outage_interval():
    ranges={q:'08:00 - 10:00' for q in Q}
    ranges['6.2']='03:00 - 07:00, 10:00 - 14:00, 16:00 - 20:0 0, 22:00 - 24:00'
    r=parse_article(html(date='7 листопада',ts='07.11.2026 02:59',ranges=ranges),
                    'https://www.cherkasyoblenergo.com/media/official-update',None)
    assert r is not None
    assert r['queues']['6.2']==[(180,420),(600,840),(960,1200),(1320,1440)]


def test_split_minute_digit_with_fragmented_colon_is_normalized():
    ranges={q:'08:00 - 10:00' for q in Q}
    ranges['6.2']='16:00 - 20 : 0 0'
    r=parse_article(html(date='7 листопада',ts='07.11.2026 02:59',ranges=ranges),
                    'https://www.cherkasyoblenergo.com/media/official-update',None)
    assert r is not None
    assert r['queues']['6.2']==[(960,1200)]

def test_invalid_intervals_rejected():
    ranges={q:'08:00 - 10:00' for q in Q};ranges['3.1']='18:30 - 18:00'
    assert parse_article(html(ranges=ranges),'https://www.cherkasyoblenergo.com/media/ok',None) is None

def test_latest_revisions_replace_the_full_day():
    first=parse_article(html('9 жовтня','08.10.2026 20:59',ranges={q:'05:00 - 07:00, 19:00 - 21:00' for q in Q}), 'https://www.cherkasyoblenergo.com/media/a',None)
    second=parse_article(html('9 жовтня','09.10.2026 16:29',ranges={q:'18:30 - 20:30' for q in Q}), 'https://www.cherkasyoblenergo.com/media/b',None)
    new=compose([first,second]);assert new['queues']['2.1']['off']==[['18:30','20:30']]
    assert new['queues']['2.1']['knownFrom']=='00:00'

def test_latest_article_is_authoritative_for_full_date():
    v=parse_article(html('9 жовтня','09.10.2026 16:29'),'https://www.cherkasyoblenergo.com/media/ok',None)
    o=compose([v]);assert o['queues']['1.1']['knownFrom']=='00:00'

def test_extract_explicit_city_address_only():
    s='вул. Берегова 1а, 1А, 4, 5, 12, вул. Благовісна 436, 442, 547, б-р. Шевченка 411'
    matches=extract_city_streets(s)
    assert ('вулиця','берегова','12','Берегова') in matches
    assert ('вулиця','благовісна','442','Благовісна') in matches
    assert ('бульвар','шевченка','411','Шевченка') in matches
    assert not any(q[2]=='999' for q in matches)

def test_news_discovery():
    raw='<a href="/media/updated-day">Оновлено графік погодинних відключень на 9 жовтня</a><a href="/other">Графік погодинних відключень</a>'
    assert parse_news_links(raw)==['https://www.cherkasyoblenergo.com/media/updated-day']

def test_pdf_discovery():
    raw=''.join('<a href="/files/'+str(i)+'.pdf">PDF</a>' for i in range(12))
    assert len(parse_pdf_links(raw))==12


def test_labeled_queue_pdf_roman_numbers():
    sample=''.join(f'<div>{i} черга, {roman} підчерга <a href="https://gita.cherkasyoblenergo.com/{i}{roman}.pdf">Відкрити</a></div>' for i in range(1,7) for roman in ('І','ІІ'))
    result=labeled_pdf_links(sample)
    assert len(result)==12
    assert result['1.1'].endswith('1І.pdf')
    assert result['1.2'].endswith('1ІІ.pdf')

def test_latest_partial_revision_resets_omitted_queues_to_on():
    a=parse_article(html(date='10 жовтня'),'https://www.cherkasyoblenergo.com/media/a',None)
    b=parse_article(html(date='10 жовтня',ts='10.10.2026 12:00',ranges={'1.1':'16:00 - 18:00'}),'https://www.cherkasyoblenergo.com/media/b',None)
    c=compose([a,b]);assert c['queues']['1.2']['off']==[]
    assert c['queues']['1.1']['off']==[['16:00','18:00']]
    assert '1.2' in c['noScheduledOutages']


def test_city_number_list_variant():
    from scripts.update_data import street_house_lists
    rows=street_house_lists('Вулиці: Благовісна,244 , 270, 341, В.Чорновола,7,9,51, Верхня Горова,139,141/1')
    assert ('вулиця','благовісна','244','Благовісна') in rows
    assert ('вулиця','вчорновола','7','В.Чорновола') in rows
    assert ('вулиця','верхнягорова','141/1','Верхня Горова') in rows


def test_exact_city_and_district_sections_are_separated(monkeypatch):
    import fitz
    from scripts.update_data import extract_sections
    class FakePage:
        def get_text(self,*args,**kwargs):
            return 'Черкаські міські ЕМ\nвул. Садова 12, 15\nЧеркаські районні ЕМ\nс. Хацьки\nвул. Перемоги 10, 12'
    monkeypatch.setattr(fitz,'open',lambda **kwargs:[FakePage()])
    content=extract_sections(b'%PDF-fake')
    assert 'Черкаси' in content and '12' in content['Черкаси']
    assert 'Хацьки' in content and 'Перемоги' in content['Хацьки']


def test_queue_number_with_trailing_period_is_recognized():
    raw=html().replace('<p>5.2 ', '<p>5.2. ').replace('<p>6.2 ', '<p>6.2. ')
    r=parse_article(raw,'https://www.cherkasyoblenergo.com/media/ok',None)
    assert r is not None
    assert len(r['queues'])==12
    assert r['queues']['5.2']==[(480,600),(1200,1320)]
    assert r['queues']['6.2']==[(480,600),(1200,1320)]


def test_alternate_hourly_format_expands_whole_queues_to_both_subqueues():
    rows = [
        ('06:00 - 07:00', '1 та 2 черги'),
        ('07:00 - 08:00', '1 та 2 черги'),
        ('08:00 - 09:00', '3 та 4 черги'),
        ('09:00 - 10:00', '3 та 4 черги'),
        ('10:00 - 11:00', '5 та 6 черги'),
        ('11:00 - 12:00', '5 та 6 черги'),
        ('12:00 - 13:00', '1 та 2 черги'),
        ('13:00 - 14:00', '1 та 2 черги'),
        ('14:00 - 15:00', '3 та 4 черги'),
        ('15:00 - 16:00', '3 та 4 черги'),
        ('16:00 - 17:00', '5 та 6 черги'),
        ('17:00 - 18:00', '5 та 6 черги'),
        ('18:00 - 19:00', '1 та 2 черги'),
        ('19:00 - 20:00', '1 та 2 черги'),
        ('20:00 - 21:00', '3 та 4 черги'),
        ('21:00 - 22:00', '3 та 4 черги'),
    ]
    table = ''.join(f'<tr><td>{hours}</td><td>{queues}</td></tr>' for hours, queues in rows)
    raw = (
        '<html><body><span>17.11.2026 21:00</span>'
        '<h1>Графік погодинних відключень (ГПВ) на 18 листопада</h1>'
        '<div>Години відключень:</div><table>' + table +
        '</table><p>Свою чергу можна дізнатися в чат-ботах</p></body></html>'
    )
    parsed = parse_article(raw, 'https://www.cherkasyoblenergo.com/media/hourly')
    assert parsed is not None
    assert len(parsed['queues']) == 12
    for queue in ('1.1', '1.2', '2.1', '2.2'):
        assert parsed['queues'][queue] == [(360, 480), (720, 840), (1080, 1200)]
    for queue in ('3.1', '3.2', '4.1', '4.2'):
        assert parsed['queues'][queue] == [(480, 600), (840, 960), (1200, 1320)]
    for queue in ('5.1', '5.2', '6.1', '6.2'):
        assert parsed['queues'][queue] == [(600, 720), (960, 1080)]

def test_non_cherkasy_branches_are_not_added_to_the_current_address_scope(monkeypatch):
    import fitz
    from scripts.update_data import extract_sections

    class FakePage:
        def get_text(self, *args, **kwargs):
            return '\n'.join([
                'ВСП Черкаські районні ЕМ',
                'с. Слобода',
                'вул. Центральна 1, 2',
                'ВСП Уманські ЕМ',
                'м. Умань, вулиці: вул. Незалежності 10, 12',
            ])

    monkeypatch.setattr(fitz, 'open', lambda **kwargs: [FakePage()])
    sections = extract_sections(b'%PDF-fake')
    assert 'Слобода' in sections
    assert 'Умань' not in sections


def test_queue_labels_tolerate_whitespace_around_the_separator_without_false_matches():
    raw = html()
    for queue in Q:
        raw = raw.replace(f'<p>{queue} ', f'<p>{queue.split(".")[0]} . {queue.split(".")[1]} ')
    raw = raw.replace('</body>', '<p>Версія 2 . 1 у примітці, без годин графіка.</p></body>')
    parsed = parse_article(raw, 'https://www.cherkasyoblenergo.com/media/spaced-queue-labels')
    assert parsed is not None
    assert len(parsed['queues']) == 12
    assert parsed['queues']['2.1'] == [(480, 600), (1200, 1320)]


def test_spaced_and_normal_queue_label_duplicate_is_rejected():
    raw = html()
    raw = raw.replace('<p>Свою чергу можна дізнатися', '<p>2 . 1 12:00 - 13:00</p><p>Свою чергу можна дізнатися')
    assert parse_article(raw, 'https://www.cherkasyoblenergo.com/media/duplicate-queue') is None


def test_december_8_latest_official_snapshot_matches_all_twelve_queues():
    import json
    from pathlib import Path
    # Keep this historical regression independent of the rolling live snapshot,
    # which intentionally retains only the current schedule days.
    document = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'december_8_latest_schedules.json').read_text('utf8'))
    day = next(item for item in document['days'] if item['date'] == '2026-12-08')
    assert day['publishedAt'] == '2026-12-08T12:37+02:00'
    expected = {
        '1.1': [['11:00','14:00'],['16:00','20:00'],['22:00','24:00']],
        '1.2': [['11:00','15:00'],['17:00','20:00'],['23:00','24:00']],
        '2.1': [['11:00','14:00'],['17:00','20:00'],['22:00','24:00']],
        '2.2': [['11:00','14:00'],['17:00','20:00'],['23:00','24:00']],
        '3.1': [['12:00','15:00'],['18:00','21:00']],
        '3.2': [['13:00','17:00'],['19:00','22:00']],
        '4.1': [['12:00','16:00'],['18:00','21:00']],
        '4.2': [['14:00','17:00'],['20:00','23:00']],
        '5.1': [['14:00','17:00'],['20:00','22:00']],
        '5.2': [['15:00','18:00'],['21:00','24:00']],
        '6.1': [['14:00','18:00'],['20:00','22:00']],
        '6.2': [['15:00','19:00'],['21:00','23:00']],
    }
    assert {queue: day['queues'][queue]['off'] for queue in expected} == expected

def test_time_ranges_tolerate_arbitrary_spacing_around_dash_and_colon():
    variants = [
        '12:00-13:00',
        '12:00- 13:00',
        '12:00 -13:00',
        '12:00 - 13:00',
        '12:00-13: 00',
        '12 :00 - 13:00',
        '12: 00 - 13 : 00',
    ]
    ranges = {queue: variants[index % len(variants)] for index, queue in enumerate(Q)}
    parsed = parse_article(
        html(date='9 грудня', ts='08.12.2026 20:10', ranges=ranges),
        'https://www.cherkasyoblenergo.com/media/spacing-in-time-ranges',
    )
    assert parsed is not None
    assert len(parsed['queues']) == 12
    assert all(parsed['queues'][queue] == [(720, 780)] for queue in Q)
