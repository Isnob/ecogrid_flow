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

function renderChart(recommendations) {
    chartNode.innerHTML = recommendations.map(item => {
        const maxAbsolutePrice = Math.max(1, ...item.hourly_costs.map(point => Math.abs(point.price_eur_per_mwh)));
        const bars = item.hourly_costs.map(point => {
            const price = Number(point.price_eur_per_mwh);
            const height = Math.max(3, Math.abs(price) / maxAbsolutePrice * 43);
            const date = new Date(point.timestamp);
            const hour = `${String(date.getUTCHours()).padStart(2, '0')}:00`;
            const classes = ['price-bar', price < 0 ? 'negative' : '', point.price_is_estimated ? 'estimated' : ''].filter(Boolean).join(' ');
            const temperature = point.temperature_c === null ? 'base PUE' : `${number(point.temperature_c)} °C`;
            const title = `${formatUtc(point.timestamp)}; ${point.minutes} мин; ${number(price)} EUR/МВт⋅ч; ${money(point.cost_eur)}; PUE ${number(point.pue)}; ${temperature}`;
            return `<div class="price-column" title="${escapeHtml(title)}">
                <span class="price-value">${number(price)}</span>
                <i class="${classes}" style="--bar-height:${height}%"></i>
                <span class="price-time">${hour}</span>
            </div>`;
        }).join('');
        return `<section class="window-chart ${item.is_fallback ? 'estimated' : ''}">
            <div class="window-chart-heading"><strong>${item.is_fallback ? 'Оценка' : 'Подтверждено'}</strong><span>${formatUtc(item.recommended_start)} — ${formatUtc(item.recommended_end)}</span></div>
            <div class="price-plot"><span class="zero-axis"></span>${bars}</div>
        </section>`;
    }).join('');
}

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
    chartCaption.textContent = response.reason ? REASON_TEXT[response.reason] : 'Почасовые значения каждого выбранного окна. Отрицательные цены показаны ниже нулевой линии.';
    renderChart(response.recommendations);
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
