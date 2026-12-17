'use strict';

const assert = require('node:assert/strict');
const {createRecommendation, ApiError, RECOMMENDATIONS_URL} = require('./api-client.js');

const request = {
    job_id: 'job-live-api',
    duration_minutes: 120,
    required_power_kw: 80,
    deadline: '2026-12-17T18:00:00Z',
    allowed_zones: ['FI']
};
const success = {
    job_id: request.job_id,
    recommendations: [{recommendation_id: 1, hourly_costs: []}],
    search_timelines: [],
    reason: null
};

function response(status, body) {
    return {
        ok: status >= 200 && status < 300,
        status,
        text: async () => typeof body === 'string' ? body : JSON.stringify(body)
    };
}

(async () => {
    let captured;
    const result = await createRecommendation(request, {
        fetchImpl: async (url, options) => {
            captured = {url, options};
            return response(200, success);
        }
    });
    assert.deepEqual(result, success);
    assert.equal(captured.url, RECOMMENDATIONS_URL);
    assert.equal(captured.url, '/api/v1/recommendations');
    assert.equal(captured.options.method, 'POST');
    assert.equal(captured.options.headers['Content-Type'], 'application/json');
    assert.equal(captured.options.headers.Authorization, undefined);
    assert.deepEqual(JSON.parse(captured.options.body), request);
    await createRecommendation(request, {
        token: 'example-token',
        fetchImpl: async (_url, options) => {
            assert.equal(options.headers.Authorization, 'Bearer example-token');
            assert.deepEqual(JSON.parse(options.body), request);
            return response(200, success);
        }
    });

    for (const [status, code] of [[401, 'unauthorized'], [422, 'invalid_request'], [503, 'data_unavailable']]) {
        const body = {error: {code, message: `HTTP ${status}`, details: []}};
        await assert.rejects(
            createRecommendation(request, {fetchImpl: async () => response(status, body)}),
            error => error instanceof ApiError && error.status === status && error.body.error.code === code
        );
    }

    await assert.rejects(
        createRecommendation(request, {fetchImpl: async () => response(503, '<html>unavailable</html>')}),
        error => error.status === 503 && error.body.error.code === 'data_unavailable'
    );
    await assert.rejects(
        createRecommendation(request, {fetchImpl: async () => { throw new Error('offline'); }}),
        error => error.status === 0 && error.body.error.code === 'network_error'
    );
    await assert.rejects(
        createRecommendation(request, {fetchImpl: async () => response(200, {unexpected: true})}),
        error => error.status === 502 && error.body.error.code === 'internal_error'
    );

    console.log('Live recommendations API client: OK');
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
