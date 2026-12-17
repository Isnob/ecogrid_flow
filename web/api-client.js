(function exposeApiClient(globalScope) {
    'use strict';

    const RECOMMENDATIONS_URL = '/api/v1/recommendations';
    const ERROR_CODES = {
        401: 'unauthorized',
        422: 'invalid_request',
        503: 'data_unavailable'
    };

    class ApiError extends Error {
        constructor(status, body) {
            super(body.error.message);
            this.name = 'ApiError';
            this.status = status;
            this.body = body;
        }
    }

    function fallbackErrorBody(status) {
        return {
            error: {
                code: ERROR_CODES[status] || 'internal_error',
                message: `API request failed with HTTP ${status}`,
                details: []
            }
        };
    }

    async function readJson(response) {
        const text = await response.text();
        if (!text) return null;
        try {
            return JSON.parse(text);
        } catch (_error) {
            return null;
        }
    }

    async function createRecommendation(request, options = {}) {
        const token = options.token?.trim();
        const fetchImpl = options.fetchImpl || globalScope.fetch;
        if (typeof fetchImpl !== 'function') {
            throw new ApiError(0, {
                error: {code: 'network_error', message: 'Fetch API is unavailable', details: []}
            });
        }

        let response;
        try {
            response = await fetchImpl(RECOMMENDATIONS_URL, {
                method: 'POST',
                headers: {
                    Accept: 'application/json',
                    'Content-Type': 'application/json',
                    ...(token ? {Authorization: `Bearer ${token}`} : {})
                },
                body: JSON.stringify(request),
                cache: 'no-store',
                redirect: 'error',
                credentials: 'same-origin',
                signal: options.signal
            });
        } catch (error) {
            if (error instanceof ApiError) throw error;
            throw new ApiError(0, {
                error: {
                    code: 'network_error',
                    message: 'Не удалось связаться с API. Проверьте, что Compose-стек запущен.',
                    details: []
                }
            });
        }

        const payload = await readJson(response);
        if (!response.ok) {
            throw new ApiError(response.status, payload?.error ? payload : fallbackErrorBody(response.status));
        }
        if (!payload || typeof payload.job_id !== 'string' || !Array.isArray(payload.recommendations)) {
            throw new ApiError(502, {
                error: {code: 'internal_error', message: 'API returned an invalid response', details: []}
            });
        }
        return payload;
    }

    const api = {createRecommendation, ApiError, RECOMMENDATIONS_URL};
    globalScope.EcoGridApi = api;
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
