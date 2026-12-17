'use strict';

const form = document.querySelector('#taskForm');
const errorBox = document.querySelector('#formError');
const emptyState = document.querySelector('#emptyState');
const resultContent = document.querySelector('#resultContent');
const recommendationsNode = document.querySelector('#recommendations');
const statusNode = document.querySelector('#resultStatus');
const chartNode = document.querySelector('#costChart');
const chartCaption = document.querySelector('#chartCaption');
const apiJson = document.querySelector('#apiJson');
const submitButton = form.querySelector('[type="submit"]');
const tokenField = document.querySelector('#apiToken');
window.addEventListener('pageshow', () => { tokenField.value = ''; });

const DATACENTER_LABELS = {
    'FI-HELSINKI-01': 'Финляндия · Хельсинки',
    'DE-FRANKFURT-01': 'Германия · Франкфурт',
    'SE-STOCKHOLM-01': 'Швеция · Стокгольм'
};
const DATACENTER_ZONES = {
    'FI-HELSINKI-01': 'FI',
    'DE-FRANKFURT-01': 'DE-LU',
    'SE-STOCKHOLM-01': 'SE3'
};
const REASON_TEXT = {
    no_confirmed_window: 'Подтверждённого окна пока нет: показана оценка по ценам, которые ещё не опубликованы.',
    baseline_estimated: 'Цена базового сценария ещё не опубликована, поэтому показатель экономии является оценочным.'
};

const parseUtcInput = value => value ? new Date(`${value}:00Z`) : null;
const formatUtc = value => `${new Intl.DateTimeFormat('ru-RU', {day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'UTC'}).format(new Date(value))} UTC`;
const money = value => new Intl.NumberFormat('ru-RU', {style: 'currency', currency: 'EUR', maximumFractionDigits: 4}).format(value);
const number = value => new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 4}).format(value);
const escapeHtml = value => String(value).replace(/[&<>"']/g, character => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;'}[character]));

function clearValidation() {
    errorBox.hidden = true;
    errorBox.textContent = '';
    form.querySelectorAll('.input-invalid').forEach(node => node.classList.remove('input-invalid'));
}

function invalidate(message, fields = []) {
    errorBox.textContent = message;
    errorBox.hidden = false;
    fields.forEach(id => document.querySelector(`#${id}`)?.classList.add('input-invalid'));
    document.querySelector(`#${fields[0]}`)?.focus();
    return null;
}

function readRequest() {
    clearValidation();
    const jobId = document.querySelector('#jobId').value.trim();
    const durationHours = Number(document.querySelector('#duration').value);
    const power = Number(document.querySelector('#power').value);
    const deadline = parseUtcInput(document.querySelector('#deadline').value);
    const earliestStart = parseUtcInput(document.querySelector('#earliestStart').value);
    const baselineStart = parseUtcInput(document.querySelector('#baselineStart').value);
    const preferredDatacenter = document.querySelector('#preferredDatacenter').value;
    const zones = [...form.querySelectorAll('[name="allowed_zones"]:checked')].map(node => node.value);
    const effectiveEarliest = earliestStart || new Date();

    if (!jobId) return invalidate('Укажите ID задачи.', ['jobId']);
    if (!Number.isFinite(durationHours) || durationHours <= 0 || !Number.isInteger(durationHours * 60)) {
        return invalidate('Длительность должна составлять целое положительное число минут.', ['duration']);
    }
    if (!Number.isFinite(power) || power <= 0) return invalidate('Мощность должна быть больше нуля.', ['power']);
    if (!deadline || Number.isNaN(deadline.getTime())) return invalidate('Укажите дедлайн выполнения.', ['deadline']);
    const latestStart = new Date(deadline.getTime() - durationHours * 3600000);
    if (effectiveEarliest > latestStart) {
        return invalidate('Дедлайн должен позволять выполнить задачу целиком.', ['duration', 'deadline']);
    }
    if (!zones.length) return invalidate('Выберите хотя бы один доступный регион.');
    if (baselineStart && (baselineStart < effectiveEarliest || baselineStart > latestStart)) {
        return invalidate('Базовый старт должен находиться внутри допустимого окна.', ['baselineStart']);
    }
    if (preferredDatacenter && !zones.includes(DATACENTER_ZONES[preferredDatacenter])) {
        return invalidate('Предпочтительный ЦОД должен находиться в выбранном регионе.', ['preferredDatacenter']);
    }
    if (!form.reportValidity()) return null;

    const request = {
        job_id: jobId,
        duration_minutes: durationHours * 60,
        required_power_kw: power,
        deadline: deadline.toISOString(),
        allowed_zones: zones
    };
    if (earliestStart) request.earliest_start = earliestStart.toISOString();
    if (baselineStart) request.baseline_start = baselineStart.toISOString();
    if (preferredDatacenter) request.preferred_datacenter_id = preferredDatacenter;
    return request;
}

function metric(label, value) {
    return `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`;
}

function recommendationCard(item, reason) {
    const fallback = item.is_fallback;
    const percent = item.estimated_savings_percent === null ? '—' : `${number(item.estimated_savings_percent)}%`;
    const fallbackNote = reason === 'baseline_estimated'
        ? 'Базовая цена ещё не опубликована, поэтому экономия рассчитана как оценка.'
        : 'Оценка, цены ещё не опубликованы. Этот вариант не запускается автоматически.';
    return `<article class="glass-card recommendation-card ${fallback ? 'estimate' : 'primary'}">
        <div class="recommendation-top"><div>
            <span class="type-badge ${fallback ? 'estimate' : 'primary'}">${fallback ? 'Оценочный вариант' : 'Подтверждённый вариант'}</span>
            <h3 class="recommendation-title">${escapeHtml(DATACENTER_LABELS[item.target_datacenter] || item.target_datacenter)}</h3>
            <span class="recommendation-id">${escapeHtml(item.target_datacenter)} · ID ${item.recommendation_id}</span>
        </div><strong>${money(item.estimated_cost_eur)}</strong></div>
        <p class="recommendation-note">${fallback ? fallbackNote : 'Окно рассчитано по подтверждённым ценам.'}</p>
        <div class="metrics">
            ${metric('Старт', formatUtc(item.recommended_start))}
            ${metric('Завершение', formatUtc(item.recommended_end))}
            ${metric('Экономия', `${money(item.estimated_savings_eur)} · ${percent}`)}
        </div>
    </article>`;
}

const chartSelect = document.querySelector('#chartDatacenter');
const chartLegend = document.querySelector('#chartLegend');
const chartColors = ['#176dde', '#7945ce', '#a65316'];
let chartTimelines = [];

function renderChart() {
    const visible = chartTimelines.filter(series =>
        !chartSelect.value || series.target_datacenter === chartSelect.value);
    const points = visible.flatMap(series => series.hours);
    if (!points.length) {
        chartLegend.replaceChildren();
        chartNode.textContent = 'Нет почасовых цен.';
        return;
    }
    const hours = [...new Set(points.map(point => Date.parse(point.timestamp)))].sort((a, b) => a - b);
    const first = hours[0];
    const last = hours.at(-1);
    const prices = points.map(point => point.price_eur_per_mwh);
    const min = Math.min(...prices);
    const max = Math.max(...prices);
    const lower = min === max ? min - 1 : min;
    const upper = min === max ? max + 1 : max;
    const x = time => first === last ? 421 : 62 + (time - first) / (last - first) * 718;
    const y = price => 22 + (upper - price) / (upper - lower) * 212;
    const timeLabel = new Intl.DateTimeFormat('ru-RU', {
        day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'UTC'
    });
    const tickCount = Math.min(5, hours.length);
    const ticks = Array.from({length: tickCount}, (_, i) =>
        hours[Math.round(i * (hours.length - 1) / Math.max(1, tickCount - 1))]);
    const grid = Array.from({length: 5}, (_, i) => {
        const price = lower + (upper - lower) * i / 4;
        const row = y(price);
        return `<line class="chart-grid-line" x1="62" y1="${row}" x2="780" y2="${row}"/>
            <text class="chart-axis-label" x="53" y="${row + 4}" text-anchor="end">${number(price)}</text>`;
    }).join('');
    const labels = ticks.map(time => `<text class="chart-axis-label" x="${x(time)}" y="254"
        text-anchor="middle">${timeLabel.format(time)}</text>`).join('');
    const lines = visible.map(series => {
        const coords = series.hours.map(point => ({
            x: x(Date.parse(point.timestamp)), y: y(point.price_eur_per_mwh), point
        }));
        const path = coords.map(point => `${point.x},${point.y}`).join(' ');
        const markers = coords.map(({x, y, point}) => `<circle class="chart-point"
            cx="${x}" cy="${y}" r="3" style="stroke:${series.color}"><title>${escapeHtml(series.target_datacenter)}
            · ${timeLabel.format(new Date(point.timestamp))} UTC · ${number(point.price_eur_per_mwh)} EUR/МВт⋅ч${point.price_is_estimated ? ' (оценка)' : ''}</title></circle>`).join('');
        return `<polyline class="price-line" style="stroke:${series.color}" points="${path}"/>${markers}`;
    }).join('');
    chartLegend.innerHTML = visible.map(series => `<span><i style="background:${series.color}"></i>
        ${escapeHtml(series.target_datacenter)}</span>`).join('');
    chartNode.innerHTML = `<svg class="cost-chart-svg" viewBox="0 0 840 275">
        ${grid}${labels}${lines}
    </svg>`;
}

function setChartTimelines(timelines) {
    chartTimelines = timelines.map((series, index) => ({
        ...series, color: chartColors[index % chartColors.length]
    }));
    chartSelect.replaceChildren(new Option('Все ЦОД', ''),
        ...chartTimelines.map(series => new Option(series.target_datacenter, series.target_datacenter)));
    chartSelect.disabled = chartTimelines.length < 2;
    renderChart();
}

chartSelect.addEventListener('change', renderChart);

function renderResult(response) {
    emptyState.hidden = true;
    resultContent.hidden = false;
    const hasConfirmed = response.recommendations.some(item => !item.is_fallback);
    statusNode.textContent = hasConfirmed ? 'Есть подтверждённый вариант' : 'Только оценка';
    statusNode.classList.toggle('warning', !hasConfirmed);
    const reason = response.reason
        ? `<aside class="glass-card reason-card"><strong>${response.reason}</strong><span>${REASON_TEXT[response.reason]}</span></aside>`
        : '';
    recommendationsNode.innerHTML = reason + response.recommendations.map(item => recommendationCard(item, response.reason)).join('');
    chartCaption.textContent = 'По горизонтали — часы UTC, по вертикали — цена в EUR/МВт⋅ч.';
    setChartTimelines(response.search_timelines ?? []);
    apiJson.textContent = JSON.stringify(response, null, 2);
    resultContent.scrollIntoView({behavior: 'smooth', block: 'start'});
}

function renderApiError(error) {
    const status = error.status || 500;
    const body = error.body || {error: {code: 'internal_error', message: error.message || 'Неизвестная ошибка', details: []}};
    const details = (body.error.details || []).map(item => `${item.field}: ${item.message}`).join('; ');
    invalidate(`Ошибка ${status} (${body.error.code}): ${body.error.message}${details ? `. ${details}` : ''}`);
    emptyState.hidden = false;
    resultContent.hidden = true;
}

function setSubmitting(submitting) {
    submitButton.disabled = submitting;
    submitButton.textContent = submitting ? 'Рассчитываем…' : 'Рассчитать оптимальное окно';
}

form.addEventListener('submit', async event => {
    event.preventDefault();
    const request = readRequest();
    if (!request) return;
    setSubmitting(true);
    try {
        const token = tokenField.value;
        renderResult(await window.EcoGridApi.createRecommendation(request, {token}));
    } catch (error) {
        renderApiError(error);
    } finally {
        setSubmitting(false);
    }
});
