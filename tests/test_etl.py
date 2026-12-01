"""
Tests para el módulo ETL
"""
import pytest
import pandas as pd
from pathlib import Path
from src.etl.process_credits import aggregate_actions_usage, aggregate_actions_usage_by_user, apply_budget_increases, build_consumption_comparison, process_licenses_and_credits

# Placeholder para tests futuros


def test_apply_budget_increases_replaces_only_matching_aliases(tmp_path):
	users = pd.DataFrame({
		'cdalias': ['rpedra', 'other', 'zero'],
		'creditos_base': [39, 19, 19],
		'creditos_base_licencia': [39, 19, 19],
	})
	budget_file = tmp_path / 'budget.xlsx'
	pd.DataFrame({
		'User': ['rpedra_indra', 'zero_indra', 'unknown_indra'],
		'Credits Available Current Month': [157000, 0, 99900],
		'By Chat': [1, 2, 3],
	}).to_excel(budget_file, index=False)

	result = apply_budget_increases(users, str(budget_file))

	assert result['creditos_base'].tolist() == [1570, 19, 0]
	assert result['creditos_base_licencia'].tolist() == [39, 19, 19]


@pytest.mark.parametrize('with_budget', [False, True])
@pytest.mark.parametrize('user_column', ['User', 'user_login'])
def test_process_licenses_and_credits_with_optional_budget(tmp_path, with_budget, user_column):
	licenses_path = tmp_path / 'licenses.xlsx'
	credits_path = tmp_path / 'credits.csv'
	output_path = tmp_path / 'processed.xlsx'
	budget_path = tmp_path / 'budget.xlsx'
	columns = ['A', 'Estado', 'Licencia', 'D', 'E', 'Proyecto', 'G',
			   'Empresa', 'I', 'Código', 'Nombre', 'Mail']
	pd.DataFrame([
		['', 'Asignada', 'Copilot Enterprise', '', '', 'P', '', 'Indra', '', 1, 'R', 'rpedra@indra.com'],
		['', 'Asignada', 'Copilot Business', '', '', 'P', '', 'Indra', '', 2, 'O', 'other@indra.com'],
	], columns=columns).to_excel(licenses_path, index=False)
	pd.DataFrame({
		'username': ['rpedra_indra', 'other_indra'],
		'quantity': [100, 200],
		'unit_type': ['ai-credits', 'ai-credits'],
		'date': ['2026-10-01', '2026-10-01'],
	}).to_csv(credits_path, index=False)
	pd.DataFrame({
		user_column: ['rpedra_indra'],
		'Credits available current month': [157000],
	}).to_excel(budget_path, index=False)

	result, saved_path = process_licenses_and_credits(
		str(licenses_path), str(credits_path), str(output_path),
		budget_file_path=str(budget_path) if with_budget else None,
	)

	assert result['creditos_base_licencia'].sum() == 58
	assert result['creditos_base'].sum() == (1589 if with_budget else 58)
	assert result['creditos_usados'].sum() == 3
	assert pd.read_excel(saved_path)['creditos_base'].sum() == result['creditos_base'].sum()


def test_apply_budget_increases_rejects_missing_columns(tmp_path):
	budget_path = tmp_path / 'budget.xlsx'
	pd.DataFrame({'User': ['rpedra_indra']}).to_excel(budget_path, index=False)

	with pytest.raises(ValueError, match='credits available current month'):
		apply_budget_increases(pd.DataFrame({'cdalias': ['rpedra'], 'creditos_base': [39]}), str(budget_path))


def test_apply_budget_increases_skips_incomplete_rows(tmp_path):
	budget_path = tmp_path / 'budget.xlsx'
	pd.DataFrame({
		'User': ['rpedra_indra', 'other_indra', None, 'zero_indra'],
		'Credits Available Current Month': [157000, None, 80000, 0],
	}).to_excel(budget_path, index=False)
	users = pd.DataFrame({'cdalias': ['rpedra', 'other', 'zero'], 'creditos_base': [39, 19, 19]})

	result = apply_budget_increases(users, str(budget_path))

	assert result['creditos_base'].tolist() == [1570, 19, 0]


def test_apply_budget_increases_rejects_malformed_matching_amount_with_row(tmp_path):
	budget_path = tmp_path / 'budget.xlsx'
	pd.DataFrame({
		'User': ['rpedra_indra', 'other_indra'],
		'Credits Available Current Month': [157000, 'not a number'],
	}).to_excel(budget_path, index=False)
	users = pd.DataFrame({'cdalias': ['rpedra', 'other'], 'creditos_base': [39, 19]})

	with pytest.raises(ValueError, match='fila\\(s\\): 3'):
		apply_budget_increases(users, str(budget_path))


def test_apply_budget_increases_ignores_malformed_unmatched_amount(tmp_path):
	budget_path = tmp_path / 'budget.xlsx'
	pd.DataFrame({
		'User': ['rpedra_indra', 'other_indra'],
		'Credits Available Current Month': [157000, 'not a number'],
	}).to_excel(budget_path, index=False)
	users = pd.DataFrame({'cdalias': ['rpedra'], 'creditos_base': [39]})

	result = apply_budget_increases(users, str(budget_path))

	assert result['creditos_base'].tolist() == [1570]


@pytest.mark.parametrize('user_column,used_column', [
	('User', 'Credits Used'),
	('user_login', 'Credits Used Current Month'),
])
def test_build_consumption_comparison_accepts_budget_formats(user_column, used_column):
	csv = pd.DataFrame({
		'username': ['rpedra_indra', 'other_indra'],
		'unit_type': ['ai-credits', 'ai-credits'],
		'quantity': [250, 100],
	})
	budget = pd.DataFrame({user_column: ['rpedra_indra'], used_column: [250]})

	result = build_consumption_comparison(csv, budget).set_index('Usuario')

	assert result.loc['rpedra', 'Credits Used Budget ($)'] == 2.5
	assert result.loc['rpedra', '¿Cuadra?'] == 'Sí'
	assert result.loc['other', '¿Aparece en Budget?'] == 'No'


def test_budget_rejects_ambiguous_user_columns(tmp_path):
	budget_path = tmp_path / 'budget.xlsx'
	pd.DataFrame({
		'User': ['old'], 'user_login': ['new'], 'Credits Available Current Month': [100],
	}).to_excel(budget_path, index=False)
	users = pd.DataFrame({'cdalias': ['new'], 'creditos_base': [19]})

	with pytest.raises(ValueError, match='contiene ambas columnas'):
		apply_budget_increases(users, str(budget_path))


def test_comparison_rejects_ambiguous_used_columns():
	csv = pd.DataFrame({'username': ['new']})
	budget = pd.DataFrame({
		'user_login': ['new'], 'Credits Used': [1], 'Credits Used Current Month': [2],
	})

	with pytest.raises(ValueError, match='contiene ambas columnas'):
		build_consumption_comparison(csv, budget)


def test_aggregate_actions_usage_sums_each_day_and_fills_missing_skus():
	data = pd.DataFrame([
		['2026-11-02', 'actions_linux', 2, 0.012, 0.006, 'minutes'],
		['2026-11-01', 'actions_linux', 3, 0.018, 0, 'minutes'],
		['2026-11-01', 'actions_linux', 4, 0.024, 0.012, 'minutes'],
		['2026-11-01', 'actions_windows', 5, 0.08, 0.04, 'minutes'],
		['2026-11-03', 'actions_storage', 999, 99, 99, 'gb'],
	], columns=['date', 'sku', 'quantity', 'gross_amount', 'net_amount', 'unit_type'])

	result = aggregate_actions_usage(data)

	assert list(result.columns) == ['date', 'sku', 'quantity', 'gross_amount', 'net_amount']
	assert list(zip(result['date'], result['sku'])) == [
		('2026-11-01', 'actions_linux'), ('2026-11-01', 'actions_windows'),
		('2026-11-02', 'actions_linux'), ('2026-11-02', 'actions_windows'),
		('2026-11-03', 'actions_linux'), ('2026-11-03', 'actions_windows'),
	]
	assert result['quantity'].tolist() == [7, 5, 2, 0, 0, 0]
	assert result['gross_amount'].tolist() == pytest.approx([0.042, 0.08, 0.012, 0, 0, 0])
	assert result['net_amount'].tolist() == pytest.approx([0.012, 0.04, 0.006, 0, 0, 0])


@pytest.mark.parametrize('column,value,message', [
	('date', 'bad-date', 'fechas'),
	('quantity', 'invalid', 'quantity'),
	('gross_amount', None, 'gross_amount'),
	('net_amount', float('inf'), 'net_amount'),
	('unit_type', 'hours', 'unidades'),
])
def test_aggregate_actions_usage_rejects_invalid_values(column, value, message):
	row = {
		'date': '2026-11-01', 'sku': 'actions_linux', 'quantity': 1,
		'gross_amount': 0.006, 'net_amount': 0, 'unit_type': 'minutes',
	}
	row[column] = value
	data = pd.DataFrame([row])

	with pytest.raises(ValueError, match=message):
		aggregate_actions_usage(data)


def test_aggregate_actions_usage_rejects_missing_columns():
	with pytest.raises(ValueError, match='gross_amount'):
		aggregate_actions_usage(pd.DataFrame(columns=['date', 'sku', 'quantity', 'net_amount']))


def test_aggregate_actions_usage_without_matching_skus():
	data = pd.DataFrame([{
		'date': '2026-11-01', 'sku': 'actions_storage',
		'quantity': 1, 'gross_amount': 2, 'net_amount': 3,
	}])

	result = aggregate_actions_usage(data)

	assert result['sku'].tolist() == ['actions_linux', 'actions_windows']
	assert result[['quantity', 'gross_amount', 'net_amount']].to_numpy().tolist() == [[0, 0, 0], [0, 0, 0]]


def test_aggregate_actions_usage_by_user():
	data = pd.DataFrame([
		['2026-11-01', 'actions_linux', 'alice', 100, 2, 1],
		['2026-11-02', 'actions_linux', 'alice', 50, 2, 1],
		['2026-11-01', 'actions_linux', 'bob', 10, 4, 3],
		['2026-11-02', 'actions_linux', None, 2, 1, 0.5],
		['2026-11-02', 'actions_linux', ' ', 3, 1, 0.5],
		['2026-11-01', 'actions_windows', 'alice', 4, 2, 1],
		['2026-11-01', 'actions_storage', 'bob', 999, 99, 99],
	], columns=['date', 'sku', 'username', 'quantity', 'gross_amount', 'net_amount'])

	result = aggregate_actions_usage_by_user(data)

	assert list(zip(result['sku'], result['username'])) == [
		('actions_linux', 'bob'), ('actions_linux', 'alice'),
		('actions_linux', '(Sin usuario)'), ('actions_windows', 'alice'),
	]
	assert result['quantity'].tolist() == [10, 150, 5, 4]
	assert result['net_amount'].tolist() == [3, 2, 1, 1]


def test_aggregate_actions_usage_by_user_requires_username():
	with pytest.raises(ValueError, match='username'):
		aggregate_actions_usage_by_user(pd.DataFrame())
