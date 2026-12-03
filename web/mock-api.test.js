'use strict';

const assert = require('node:assert/strict');
const {createRecommendationResponse, MockApiError} = require('./mock-api.js');

const request = {
    job_id: 'job-k4-contract',
    duration_minutes: 150,
    required_power_kw: 80,
    earliest_start: '2026-12-04T08:00:00Z',
    baseline_start: '2026-12-04T09:00:00Z',
    deadline: '2026-12-05T08:00:00Z',
    allowed_zones: ['FI'],
    preferred_datacenter_id: 'FI-HELSINKI-01'
};

const response = createRecommendationResponse(request);
assert.deepEqual(Object.keys(response).sort(), ['job_id', 'reason', 'recommendations']);
assert.equal(response.job_id, request.job_id);
assert.equal(response.reason, null);
assert.deepEqual(response.recommendations.map(item => item.is_fallback), [false, true]);

const recommendationKeys = [
    'baseline_cost_eur', 'estimated_cost_eur', 'estimated_savings_eur',
    'estimated_savings_percent', 'hourly_costs', 'is_fallback',
    'recommendation_id', 'recommended_end', 'recommended_start', 'target_datacenter'
];
const hourlyCostKeys = [
    'cost_eur', 'minutes', 'price_eur_per_mwh', 'price_is_estimated',
    'pue', 'temperature_c', 'timestamp'
];

for (const item of response.recommendations) {
    assert.deepEqual(Object.keys(item).sort(), recommendationKeys);
    assert.equal(typeof item.recommendation_id, 'number');
    assert.equal(item.target_datacenter, 'FI-HELSINKI-01');
    assert.deepEqual(item.hourly_costs.map(point => point.minutes), [60, 60, 30]);
    assert.deepEqual(Object.keys(item.hourly_costs[0]).sort(), hourlyCostKeys);
    assert.equal(item.estimated_cost_eur, Number(item.hourly_costs.reduce((sum, point) => sum + point.cost_eur, 0).toFixed(4)));
}
assert.ok(response.recommendations.some(item => item.hourly_costs.some(point => point.price_eur_per_mwh < 0)));
assert.ok(response.recommendations[1].hourly_costs.every(point => point.price_is_estimated));

const noWindow = createRecommendationResponse(request, 'no_confirmed_window');
assert.equal(noWindow.reason, 'no_confirmed_window');
assert.equal(noWindow.recommendations.length, 1);
assert.equal(noWindow.recommendations[0].is_fallback, true);
assert.ok(noWindow.recommendations[0].hourly_costs.some(point => point.price_is_estimated));

const baselineEstimated = createRecommendationResponse(request, 'baseline_estimated');
assert.equal(baselineEstimated.reason, 'baseline_estimated');
assert.equal(baselineEstimated.recommendations.length, 1);
assert.equal(baselineEstimated.recommendations[0].is_fallback, true);
assert.ok(baselineEstimated.recommendations[0].hourly_costs.every(point => !point.price_is_estimated));

for (const [scenario, status, code] of [
    ['401', 401, 'unauthorized'],
    ['422', 422, 'invalid_request'],
    ['503', 503, 'data_unavailable']
]) {
    assert.throws(
        () => createRecommendationResponse(request, scenario),
        error => error instanceof MockApiError && error.status === status && error.body.error.code === code
    );
}

assert.throws(
    () => createRecommendationResponse({...request, preferred_datacenter_id: 'DE-FRANKFURT-01'}),
    error => error.status === 422 && error.body.error.details.some(detail => detail.field === 'preferred_datacenter_id')
);

console.log('K4 RecommendationResponse mock: OK');
