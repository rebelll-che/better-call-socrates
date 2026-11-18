"""Offline regression tests for the new Lenin templates; no old inventory main."""
import hashlib
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect_lenin as cl


def record(tmp_path, monkeypatch, html, suffix='/08/028.htm'):
    monkeypatch.setattr(cl, 'ROOT', tmp_path)
    raw=('<meta charset="utf-8">'+html).encode()
    target=tmp_path/'sample.html';target.write_bytes(raw)
    return {'url':cl.BASE+'lenin-cworks'+suffix,'path':'sample.html','sha256':hashlib.sha256(raw).hexdigest()}


def test_nested_notes_keep_each_side_in_order(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<table><td>导航<hr color="#808080"><p>正文甲<div>正文乙<hr color="#C0C0C0" width="60%"><p>注一</p></div><p>注二</p></td></table>')
    body,notes,check=cl.LeninPage(source,{}).convert()
    assert '正文甲' in body and '正文乙' in body
    assert '注一' not in body and '注二' not in body
    assert notes.index('注一')<notes.index('注二')
    assert '导航' not in body+notes
    assert check['all_text_nodes_visited_once']


def test_university_unclosed_paragraph_keeps_whole_article(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<div class="v_news_content"><p><span>【书名】书目</span><span>【正文】</span><p>编者注</p><p>正文开头◎第556页◎</p><p>正文结尾</p><p>载于1925年</p></div><footer>网站页脚</footer>')
    source['url']='https://www.xaipe.edu.cn/szb/info/1086/1291.htm'
    body,notes,check=cl.LeninPage(source,{}).convert()
    assert all(t in body for t in ['编者注','正文开头','正文结尾','载于1925年'])
    assert '书目' not in body and '网站页脚' not in body and '◎第' not in body
    assert not notes and check['all_text_nodes_visited_once']


def test_table_merged_cells_and_footnote_are_retained(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<hr color="#808080"><h3>章节</h3><table><tr><th rowspan="2">类别</th><td>值甲<sup>2</sup></td></tr><tr><td>值乙</td></tr></table><p>尾段</p><hr color="#C0C0C0" width="60%"><p>末注</p>')
    body,notes,check=cl.LeninPage(source,{}).convert()
    assert 'rowspan="2"' in body and '<sup>2</sup>' in body
    assert all(t in body for t in ['类别','值甲','值乙','尾段'])
    assert notes=='末注' and check['tables_preserved_as_html']==1


def test_only_duplicate_conclusion_tail_is_removed(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<hr color="#808080"><p>第六章必要的重复论证</p><h3>结　论 开头</h3><p>重复结论段</p><hr color="#C0C0C0" width="60%"><p>第六章末注</p>',suffix='/18/009.htm')
    page=cl.SkillPage(source,{},'materialism-and-empirio-criticism')
    body,notes,_=page.convert()
    assert '第六章必要的重复论证' in body and '重复结论段' not in body
    assert notes=='第六章末注' and page.adjustments


def test_decorative_cover_is_explicitly_omitted(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<hr color="#808080"><p>正文</p><img src="012.jpg"><p>结尾</p>',suffix='/01/004.htm')
    page=cl.SkillPage(source,{},'friends-of-the-people')
    body,notes,check=page.convert()
    assert '正文' in body and '结尾' in body and '![' not in body
    assert len(page.omitted)==1 and check['image_references']==0


def test_approved_scope_is_25_unique_works():
    assert len(cl.WORKS)==25
    assert len({w[0] for w in cl.WORKS})==25
    assert len(next(w for w in cl.WORKS if w[0]=='two-tactics-of-social-democracy')[3])==15
    assert not any('哲学笔记'==w[1] for w in cl.WORKS)


def test_numeric_figure_omission_is_explicit_without_rewriting_digits(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<hr color="#808080"><p>原著数字3000万、11000万。</p><img src="049.png"><p>原著分析保留。</p>',suffix='/37/049.htm')
    page=cl.SkillPage(source,{},'economics-and-politics-of-dictatorship')
    body,notes,check=page.convert()
    assert '原著数字3000万、11000万。' in body and '原著分析保留。' in body
    assert '整理说明：' in body and '完整逐项数值不在本稿中' in body
    assert '![' not in body and '<img' not in body and check['image_references']==0
    assert page.omitted_figures[0]['decision']=='numeric_details_omitted'
    assert not (tmp_path/'assets').exists()


def test_auxiliary_diagram_keeps_its_original_explanation(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<hr color="#808080"><p>为什么它向C而不向D或F运动？</p><img src="006-1.png"><p>以下为原著论证。</p>',suffix='/18/006.htm')
    page=cl.SkillPage(source,{},'materialism-and-empirio-criticism')
    body,notes,check=page.convert()
    assert '为什么它向C而不向D或F运动？' in body and '以下为原著论证。' in body
    assert '![' not in body and page.omitted_figures[0]['decision']=='adjacent_prose_explains_diagram'
    assert check['all_text_nodes_visited_once']


def test_unreviewed_figure_is_not_silently_dropped(tmp_path, monkeypatch):
    source=record(tmp_path,monkeypatch,'<hr color="#808080"><p>正文</p><img src="unknown.png">',suffix='/37/049.htm')
    with pytest.raises(KeyError):
        cl.SkillPage(source,{},'economics-and-politics-of-dictatorship').convert()
