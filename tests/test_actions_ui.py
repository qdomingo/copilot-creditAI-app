from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import config


@pytest.mark.parametrize('include_windows', [False, True])
def test_actions_shows_net_consumption_and_totals(monkeypatch, tmp_path, include_windows):
    rows = [
        ['2026-11-01', 'actions_linux', 10, 0.08, 0.03],
        ['2026-11-02', 'actions_linux', 20, 0.16, 0.06],
    ]
    if include_windows:
        rows.append(['2026-11-02', 'actions_windows', 5, 0.10, 0.04])
    csv = BytesIO(pd.DataFrame(
        rows, columns=['date', 'sku', 'quantity', 'gross_amount', 'net_amount']
    ).to_csv(index=False).encode('utf-8'))
    original_uploader = st.file_uploader

    def file_uploader(label, *args, **kwargs):
        if kwargs.get('key') == 'actions_uploader':
            return csv
        return original_uploader(label, *args, **kwargs)

    monkeypatch.setattr(config, 'PROCESSED_DIR', tmp_path)
    monkeypatch.setattr(st, 'file_uploader', file_uploader)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'src' / 'app.py')).run()

    assert not app.exception
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics['Consumo ($) Actions Linux'] == '0.0900'
    assert metrics['Consumo ($) Actions Windows'] == ('0.0400' if include_windows else '0.0000')
    totals = app.dataframe[0].value.set_index('Acción')
    assert totals['Fecha'].tolist() == ['Total', 'Total']
    assert totals.loc['actions_linux', ['Minutos', 'Gross Amount ($)', 'Net Amount ($)']].tolist() == pytest.approx([30, 0.24, 0.09])
    assert totals.loc['actions_windows', ['Minutos', 'Gross Amount ($)', 'Net Amount ($)']].tolist() == pytest.approx(
        [5, 0.10, 0.04] if include_windows else [0, 0, 0]
    )
    assert 'font-weight: bold' in app.dataframe[0].proto.arrow_data.styler.styles
    assert app.dataframe[1].value['Fecha'].tolist() == ['2026-11-01', '2026-11-01', '2026-11-02', '2026-11-02']
    assert any('username' in warning.value for warning in app.warning)
    assert any('consumo por repositorio' in warning.value for warning in app.warning)


@pytest.mark.parametrize('include_windows', [False, True])
def test_actions_shows_user_tables_sorted_by_net_consumption(monkeypatch, tmp_path, include_windows):
    rows = [
        ['2026-11-01', 'actions_linux', 'alice', 100, 2, 1],
        ['2026-11-02', 'actions_linux', 'alice', 50, 2, 1],
        ['2026-11-01', 'actions_linux', 'bob', 10, 4, 3],
    ]
    if include_windows:
        rows.append(['2026-11-02', 'actions_windows', 'alice', 5, 1, 0.5])
    csv = BytesIO(pd.DataFrame(
        rows, columns=['date', 'sku', 'username', 'quantity', 'gross_amount', 'net_amount']
    ).to_csv(index=False).encode('utf-8'))
    original_uploader = st.file_uploader

    def file_uploader(label, *args, **kwargs):
        if kwargs.get('key') == 'actions_uploader':
            return csv
        return original_uploader(label, *args, **kwargs)

    monkeypatch.setattr(config, 'PROCESSED_DIR', tmp_path)
    monkeypatch.setattr(st, 'file_uploader', file_uploader)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'src' / 'app.py')).run()

    assert not app.exception
    linux, windows = [table.value for table in app.dataframe[-2:]]
    assert linux.columns.tolist() == ['Usuario', 'Minutos', 'Net Amount ($)']
    assert linux['Usuario'].tolist() == ['bob', 'alice']
    assert linux['Minutos'].tolist() == [10, 150]
    assert linux['Net Amount ($)'].tolist() == [3, 2]
    assert windows['Usuario'].tolist() == (['alice'] if include_windows else [])
    assert windows['Minutos'].tolist() == ([5] if include_windows else [])
    assert any('repository' in warning.value for warning in app.warning)

    app.text_input(key='actions_filter_actions_linux').set_value('ALIC').run()
    app.text_input(key='actions_filter_actions_windows').set_value('ali').run()
    assert app.dataframe[-1].value['Usuario'].tolist() == (['alice'] if include_windows else [])
    app.text_input(key='actions_filter_actions_windows').set_value('[').run()
    assert not app.exception
    linux, windows = [table.value for table in app.dataframe[-2:]]
    assert linux['Usuario'].tolist() == ['alice']
    assert linux['Minutos'].tolist() == [150]
    assert windows.empty
    assert app.dataframe[0].value['Fecha'].tolist() == ['Total', 'Total']
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics['Consumo ($) Actions Linux'] == '5.0000'


def test_actions_user_search_shows_unaggregated_interactions(monkeypatch, tmp_path):
    rows = [
        ['2026-11-01', 'actions_linux', 'alice', 10, 0.1, 0.05, 'repo-a'],
        ['2026-11-01', 'actions_linux', 'alice', 10, 0.1, 0.05, 'repo-a'],
        ['2026-11-02', 'actions_windows', 'ALICE', 5, 0.2, 0.1, 'repo-b'],
        ['2026-11-02', 'actions_linux', 'alice2', 20, 0.3, 0.2, 'repo-c'],
        ['2026-11-02', 'actions_storage', 'alice', 30, 0.4, 0.3, 'repo-d'],
    ]
    csv = BytesIO(pd.DataFrame(
        rows, columns=['date', 'sku', 'username', 'quantity', 'gross_amount', 'net_amount', 'repository']
    ).to_csv(index=False).encode('utf-8'))
    original_uploader = st.file_uploader

    def file_uploader(label, *args, **kwargs):
        if kwargs.get('key') == 'actions_uploader':
            return csv
        return original_uploader(label, *args, **kwargs)

    monkeypatch.setattr(config, 'PROCESSED_DIR', tmp_path)
    monkeypatch.setattr(st, 'file_uploader', file_uploader)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'src' / 'app.py')).run()
    app.text_input(key='actions_user_search').set_value('alice').run()
    app.selectbox(key='actions_user_selection').select('alice').run()

    assert not app.exception
    table = next(table.value for table in app.dataframe if 'Repository' in table.value.columns)
    assert table.columns.tolist() == ['Fecha', 'Acción', 'Minutos', 'Gross Amount ($)', 'Net Amount ($)', 'Repository']
    assert table['Acción'].tolist() == ['actions_linux', 'actions_linux', 'actions_windows']
    assert table['Minutos'].tolist() == [10, 10, 5]
    assert table['Gross Amount ($)'].tolist() == [0.1, 0.1, 0.2]
    assert table['Net Amount ($)'].tolist() == [0.05, 0.05, 0.1]
    assert table['Repository'].tolist() == ['repo-a', 'repo-a', 'repo-b']

    app.text_input(key='actions_user_search').set_value('[').run()
    assert not app.exception
    assert any('No se encontraron usuarios' in info.value for info in app.info)


@pytest.mark.parametrize('include_windows', [False, True])
@pytest.mark.parametrize('include_username', [False, True])
def test_actions_repository_summary_filters_and_detail(monkeypatch, tmp_path, include_windows, include_username):
    rows = [
        ['2026-11-01', 'actions_linux', 'repo-a', 10, 0.1, 0.05],
        ['2026-11-01', 'actions_linux', 'repo-a', 10, 0.1, 0.05],
        ['2026-11-02', 'actions_linux', 'repo-b', 5, 0.4, 0.3],
        ['2026-11-02', 'actions_storage', 'repo-a', 999, 99, 99],
        ['2026-11-02', 'actions_linux', None, 2, 0.02, 0.01],
    ]
    if include_windows:
        rows.append(['2026-11-02', 'actions_windows', 'repo-a', 3, 0.06, 0.04])
    data = pd.DataFrame(
        rows, columns=['date', 'sku', 'repository', 'quantity', 'gross_amount', 'net_amount']
    )
    if include_username:
        data['username'] = ['alice', 'bob', 'charlie', 'alice', None] + (['diana'] if include_windows else [])
    csv = BytesIO(data.to_csv(index=False).encode('utf-8'))
    original_uploader = st.file_uploader

    def file_uploader(label, *args, **kwargs):
        if kwargs.get('key') == 'actions_uploader':
            return csv
        return original_uploader(label, *args, **kwargs)

    monkeypatch.setattr(config, 'PROCESSED_DIR', tmp_path)
    monkeypatch.setattr(st, 'file_uploader', file_uploader)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'src' / 'app.py')).run()
    assert not app.exception
    linux, windows = [table.value for table in app.dataframe[-2:]]
    assert linux['Repositorio'].tolist() == ['repo-b', 'repo-a', '(Sin repositorio)']
    assert linux['Minutos'].tolist() == [5, 20, 2]
    assert linux['Net Amount ($)'].tolist() == pytest.approx([0.3, 0.1, 0.01])
    assert windows['Repositorio'].tolist() == (['repo-a'] if include_windows else [])

    app.text_input(key='actions_repository_filter_actions_linux').set_value('REPO-A').run()
    app.text_input(key='actions_repository_filter_actions_windows').set_value('[').run()
    assert not app.exception
    assert app.dataframe[-2].value['Repositorio'].tolist() == ['repo-a']
    assert app.dataframe[-1].value.empty

    app.text_input(key='actions_repository_search').set_value('REPO-A').run()
    app.selectbox(key='actions_repository_selection').select('repo-a').run()
    assert not app.exception
    detail = app.dataframe[-1].value
    assert detail.columns.tolist() == [
        'Fecha', 'Acción', 'Minutos', 'Gross Amount ($)', 'Net Amount ($)', 'Repository'
    ] + (['Usuario'] if include_username else [])
    if include_username:
        assert detail['Usuario'].tolist() == (['alice', 'bob', 'diana'] if include_windows else ['alice', 'bob'])
    else:
        assert any('usuario de cada interacción' in warning.value for warning in app.warning)
    assert detail['Minutos'].tolist() == ([10, 10, 3] if include_windows else [10, 10])
    assert detail['Repository'].eq('repo-a').all()
    assert detail['Gross Amount ($)'].tolist() == ([0.1, 0.1, 0.06] if include_windows else [0.1, 0.1])
    assert detail['Net Amount ($)'].tolist() == ([0.05, 0.05, 0.04] if include_windows else [0.05, 0.05])

    app.text_input(key='actions_repository_search').set_value('[').run()
    assert not app.exception
    assert any('No se encontraron repositorios' in info.value for info in app.info)
