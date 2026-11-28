"""Regression tests for the 12 October 2026 publication and partial failures."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from scripts import update_data as importer

TZ = ZoneInfo('Europe/Kyiv')
OFFICIAL_12 = '''<html><title>АТ «Черкасиобленерго»</title><body>
<div>11.10.2026 19:42</div><h1>Графік погодинних відключень (ГПВ) на 12 жовтня</h1>
<p>Години відсутності електропостачання:</p>
<p>1.1 06:00 - 08:00, 16:00 - 18:00</p>
<p>1.2 08:00 - 10:00, 16:00 - 18:00</p>
<p>2.1 08:00 - 10:00, 20:00 - 22:00</p>
<p>2.2 16:00 - 18:00</p>
<p>3.1 15:00 - 16:00, 20:00 - 22:00</p>
<p>3.2 10:00 - 12:00, 18:00 - 20:00</p>
<p>4.1 10:00 - 12:00</p>
<p>4.2 14:00 - 16:00, 22:00 - 24:00</p>
<p>5.1 12:00 - 14:00, 18:00 - 20:00</p>
<p>5.2 12:00 - 14:00, 18:00 - 20:00</p>
<p>6.1 20:00 - 22:00</p>
<p>6.2 14:00 - 16:00, 22:00 - 24:00</p>
<p>Свою чергу/підчергу</p></body></html>'''
NEWS = '''<html><head><title>Новини — Черкасиобленерго</title></head><body>
<a href="/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-12-zhovtnya">Графік погодинних відключень (ГПВ) на 12 жовтня</a>
<a href="/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-9-zhovtnya">Графік погодинних відключень (ГПВ) на 9 жовтня</a>
</body></html>'''

def test_official_12_october_queue_times_are_parsed():
    parsed = importer.parse_article(OFFICIAL_12, 'https://www.cherkasyoblenergo.com/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-12-zhovtnya')
    assert parsed['date'] == '2026-10-12'
    assert parsed['publishedAt'] == '2026-10-11T19:42+03:00'
    assert len(parsed['queues']) == 12
    assert parsed['queues']['1.1'] == [(360, 480), (960, 1080)]
    assert parsed['queues']['6.2'] == [(840, 960), (1320, 1440)]


def test_old_broken_article_does_not_block_tomorrows_new_graph(monkeypatch,tmp_path):
    monkeypatch.setattr(importer, 'DATA', tmp_path)
    def fake_fetch(session, url):
        if '/news?' in url: return NEWS
        if '12-zhovtnya' in url: return OFFICIAL_12
        raise requests.RequestException('Old article temporarily unavailable')
    monkeypatch.setattr(importer, 'fetch', fake_fetch)
    result = importer.update_schedules(None, now=datetime(2026, 10, 11, 20, 17, tzinfo=TZ))
    day = next(d for d in result['days'] if d['date'] == '2026-10-12')
    assert day['verified'] is True
    assert day['queues']['1.1']['off'] == [['06:00','08:00'],['16:00','18:00']]
    assert result['reviewPending'] is False  # only an older 9 Oct article failed
    persisted = json.loads((tmp_path/'schedules.json').read_text('utf8'))
    assert '2026-10-12' in [d['date'] for d in persisted['days']]
    review = json.loads((tmp_path/'source_review.json').read_text('utf8'))
    assert review['warningCount'] == 1


def test_missing_schedule_remains_unconfirmed_if_an_article_fails(monkeypatch,tmp_path):
    monkeypatch.setattr(importer, 'DATA', tmp_path)
    monkeypatch.setattr(importer, 'fetch', lambda sess,url: NEWS if '/news?' in url else '<html><body>Site blocked</body></html>')
    result = importer.update_schedules(None, now=datetime(2026,10,11,20,17,tzinfo=TZ))
    assert result['reviewPending'] is True
    assert '2026-10-12' not in [d['date'] for d in result['days']]


def test_unreadable_index_preserves_previous_data(monkeypatch,tmp_path):
    monkeypatch.setattr(importer,'DATA',tmp_path)
    previous={'days':[{'date':'2026-10-11','verified':True,'queues':{}}]}
    (tmp_path/'schedules.json').write_text(json.dumps(previous))
    monkeypatch.setattr(importer,'fetch',lambda sess,url:'<html><body>Wrong site</body></html>')
    import pytest
    with pytest.raises(RuntimeError,match='Unrecognized'):
        importer.update_schedules(None,now=datetime(2026,10,11,20,17,tzinfo=TZ))
    assert json.loads((tmp_path/'schedules.json').read_text())==previous


def test_split_hour_from_edited_cms_article_is_repaired_without_corrupting_queue_ids():
    normalize = importer.normalize_article_clocks
    assert normalize('Черга 1 6:00 - 18:00') == 'Черга 16:00 - 18:00'
    assert normalize('1.1 06:00 - 08:00') == '1.1 06:00 - 08:00'
    assert normalize('Черга 2 3:00 - 24:00') == 'Черга 23:00 - 24:00'

def test_news_listing_deduplicates_same_media_path_with_language_query_variants():
    html = '''<html><body>
    <a href="/media/hrafik-na-21-lystopada">Графік погодинних відключень на 21 листопада</a>
    <a href="/media/hrafik-na-21-lystopada?lang=uk">Графік погодинних відключень на 21 листопада</a>
    <a href="https://cherkasyoblenergo.com/media/hrafik-na-21-lystopada">Графік погодинних відключень на 21 листопада</a>
    </body></html>'''
    links = importer.parse_news_links(html)
    assert len(links) == 1
    assert '/media/hrafik-na-21-lystopada' in links[0]

UPDATED_AND_BASE_NEWS = '''<html><head><title>Новини — Черкасиобленерго</title></head><body>
<a href="/media/onovleno-hrafik-pohodynnykh-vidklyuchen-hpv-na-12-zhovtnya">Оновлено графік погодинних відключень (ГПВ) на 12 жовтня</a>
<a href="/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-12-zhovtnya?lang=uk">Графік погодинних відключень (ГПВ) на 12 жовтня</a>
</body></html>'''


def test_older_unreadable_article_does_not_block_newer_verified_revision(monkeypatch, tmp_path):
    monkeypatch.setattr(importer, 'DATA', tmp_path)
    updated = OFFICIAL_12.replace(
        '<h1>Графік погодинних відключень',
        '<h1>Оновлено графік погодинних відключень',
    ).replace('11.10.2026 19:42', '11.10.2026 19:42')
    older_broken = '''<html><body><div>11.10.2026 19:30</div>
    <h1>Графік погодинних відключень (ГПВ) на 12 жовтня</h1>
    <p>Текст публікації тимчасово недоступний</p></body></html>'''

    def fake_fetch(session, url):
        if '/news?' in url:
            return UPDATED_AND_BASE_NEWS
        if url.endswith('/?lang=uk'):
            return '<html><body></body></html>'
        if 'onovleno-hrafik' in url:
            return updated
        if 'hrafik-pohodynnykh' in url:
            return older_broken
        raise AssertionError(url)

    monkeypatch.setattr(importer, 'fetch', fake_fetch)
    result = importer.update_schedules(None, now=datetime(2026, 10, 11, 20, 17, tzinfo=TZ))
    assert result['reviewPending'] is False
    day = next(d for d in result['days'] if d['date'] == '2026-10-12')
    assert day['verified'] is True
    review = json.loads((tmp_path/'source_review.json').read_text('utf8'))
    assert review['warningCount'] == 0
    assert review['items'] == []


def test_two_unreadable_articles_for_same_date_create_one_attention_item(monkeypatch, tmp_path):
    monkeypatch.setattr(importer, 'DATA', tmp_path)
    updated_broken = '''<html><body><div>11.10.2026 19:42</div>
    <h1>Оновлено графік погодинних відключень (ГПВ) на 12 жовтня</h1>
    <p>Текст публікації тимчасово недоступний</p></body></html>'''
    older_broken = '''<html><body><div>11.10.2026 19:30</div>
    <h1>Графік погодинних відключень (ГПВ) на 12 жовтня</h1>
    <p>Текст публікації тимчасово недоступний</p></body></html>'''

    def fake_fetch(session, url):
        if '/news?' in url:
            return UPDATED_AND_BASE_NEWS
        if url.endswith('/?lang=uk'):
            return '<html><body></body></html>'
        if 'onovleno-hrafik' in url:
            return updated_broken
        if 'hrafik-pohodynnykh' in url:
            return older_broken
        raise AssertionError(url)

    monkeypatch.setattr(importer, 'fetch', fake_fetch)
    result = importer.update_schedules(None, now=datetime(2026, 10, 11, 20, 17, tzinfo=TZ))
    assert result['reviewPending'] is True
    review = json.loads((tmp_path/'source_review.json').read_text('utf8'))
    assert review['warningCount'] == 1
    assert len(review['items']) == 1
    assert 'onovleno-hrafik' in review['items'][0]['source']

def test_21_november_official_article_with_split_16_hour_is_parsed():
    article = '''<html><body><div>20.11.2026 21:33</div>
    <h1>Графік погодинних відключень (ГПВ) на 21 листопада</h1>
    <p>Години відсутності електропостачання по області:</p>
    <p>1.1 06:00 - 08:00, 11:00 - 14:00, 1 6:00 - 19:00, 22:00 - 24:00</p>
    <p>1.2 00:00 - 02:00, 06:00 - 08:00, 11:00 - 13:00, 18:00 - 21:00</p>
    <p>2.1 04:00 - 06:00, 11:00 - 14:00, 16:00 - 19:00, 23:00 - 24:00</p>
    <p>2.2 00:00 - 02:00, 06:00 - 08:00, 11:00 - 13:00, 17:00 - 20:00</p>
    <p>3.1 00:00 - 02:00, 06:00 - 08:00, 13:00 - 15:00, 18:00 - 21:00</p>
    <p>3.2 08:00 - 11:00, 13:00 - 16:00, 19:00 - 22:00</p>
    <p>Свою чергу/підчергу можна дізнатися у чат-ботах</p></body></html>'''
    parsed = importer.parse_article(article, 'https://www.cherkasyoblenergo.com/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-21-lystopada')
    assert parsed['date'] == '2026-11-21'
    assert parsed['queues']['1.1'] == [(360, 480), (660, 840), (960, 1140), (1320, 1440)]


def test_updated_article_found_on_homepage_supersedes_news_index_revision(monkeypatch, tmp_path):
    monkeypatch.setattr(importer, 'DATA', tmp_path)
    news = '''<html><head><title>Новини — Черкасиобленерго</title></head><body>
    <a href="/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-28-lystopada">Графік погодинних відключень (ГПВ) на 28 листопада</a>
    </body></html>'''
    homepage = '''<html><body>
    <a href="/media/onovleno-hrafik-pohodynnykh-vidklyuchen-hpv-na-28-lystopada-2?lang=uk">Оновлено графік погодинних відключень (ГПВ) на 28 листопада</a>
    </body></html>'''
    original = '''<html><body><div>28.11.2026 09:59</div>
    <h1>Графік погодинних відключень (ГПВ) на 28 листопада</h1>
    <p>Години відсутності електропостачання:</p>
    <p>2.1 13:00 - 16:00, 19:00 - 22:00</p></body></html>'''
    updated = '''<html><body><div>28.11.2026 15:09</div>
    <h1>Оновлено графік погодинних відключень (ГПВ) на 28 листопада</h1>
    <p>Години відсутності електропостачання:</p>
    <p>2.1 13:00 - 16:00, 18:00 - 22:00</p></body></html>'''

    def fake_fetch(session, url):
        if url.endswith('/news?lang=uk'):
            return news
        if url.endswith('/?lang=uk'):
            return homepage
        if '/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-28-lystopada' in url:
            return original
        if '/media/onovleno-hrafik-pohodynnykh-vidklyuchen-hpv-na-28-lystopada-2' in url:
            return updated
        return '<html><body>No schedule article</body></html>'

    monkeypatch.setattr(importer, 'fetch', fake_fetch)
    result = importer.update_schedules(
        None, now=datetime(2026, 11, 28, 18, 57, tzinfo=TZ)
    )
    day = next(item for item in result['days'] if item['date'] == '2026-11-28')
    assert day['publishedAt'] == '2026-11-28T15:09+02:00'
    assert day['source'].endswith('onovleno-hrafik-pohodynnykh-vidklyuchen-hpv-na-28-lystopada-2?lang=uk')
    assert day['queues']['2.1']['off'] == [['13:00', '16:00'], ['18:00', '22:00']]
    assert result['reviewPending'] is False


def test_homepage_discovery_failure_does_not_block_news_index_import(monkeypatch, tmp_path):
    monkeypatch.setattr(importer, 'DATA', tmp_path)
    news = '''<html><head><title>Новини — Черкасиобленерго</title></head><body>
    <a href="/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-28-lystopada">Графік погодинних відключень (ГПВ) на 28 листопада</a>
    </body></html>'''
    original = '''<html><body><div>28.11.2026 09:59</div>
    <h1>Графік погодинних відключень (ГПВ) на 28 листопада</h1>
    <p>Години відсутності електропостачання:</p>
    <p>2.1 13:00 - 16:00, 19:00 - 22:00</p></body></html>'''

    def fake_fetch(session, url):
        if url.endswith('/news?lang=uk'):
            return news
        if url.endswith('/?lang=uk'):
            raise requests.ConnectionError('homepage unavailable')
        if '/media/hrafik-pohodynnykh-vidklyuchen-hpv-na-28-lystopada' in url:
            return original
        return '<html><body>No schedule article</body></html>'

    monkeypatch.setattr(importer, 'fetch', fake_fetch)
    result = importer.update_schedules(
        None, now=datetime(2026, 11, 28, 18, 57, tzinfo=TZ)
    )
    day = next(item for item in result['days'] if item['date'] == '2026-11-28')
    assert day['queues']['2.1']['off'] == [['13:00', '16:00'], ['19:00', '22:00']]
    assert result['reviewPending'] is False
