(function exposeMockApi(globalScope) {
    'use strict';

    const DATACENTERS = {
        FI: {id: 'FI-HELSINKI-01', pue: 1.15, temperature: 4},
        'DE-LU': {id: 'DE-FRANKFURT-01', pue: 1.25, temperature: 10},
        SE3: {id: 'SE-STOCKHOLM-01', pue: 1.15, temperature: 5}
    };
    const DATACENTER_ZONES = Object.fromEntries(
        Object.entries(DATACENTERS).map(([zone, datacenter]) => [datacenter.id, zone])
    );
    const CONFIRMED_PRICES = [46, 19, -8, 12, 35, 41, 52, 48];
    const ESTIMATED_PRICES = [30, 14, -11, -3, 22, 29, 37, 40];

    class MockApiError extends Error {
        constructor(status, code, message, details = []) {
            super(message);
            this.name = 'MockApiError';
            this.status = status;
            this.body = {error: {code, message, details}};
        }
    }

    const round = (value, digits = 4) => Number(value.toFixed(digits));
    const addMinutes = (value, minutes) => new Date(new Date(value).getTime() + minutes * 60000);

    function floorHour(value) {
        const result = new Date(value);
        result.setUTCMinutes(0, 0, 0);
        return result;
    }

    function ceilHour(value) {
        const original = new Date(value);
        const result = floorHour(original);
        if (result.getTime() < original.getTime()) result.setUTCHours(result.getUTCHours() + 1);
        return result;
    }

    function requestContext(request) {
        const details = [];
        const allowedZones = Array.isArray(request.allowed_zones) ? request.allowed_zones : [];
        const earliestStart = request.earliest_start ? new Date(request.earliest_start) : new Date();
        const deadline = new Date(request.deadline);
        const duration = request.duration_minutes;

        if (typeof request.job_id !== 'string' || !request.job_id.trim() || request.job_id.length > 100) {
            details.push({field: 'job_id', message: 'Must contain from 1 to 100 characters'});
        }
        if (!Number.isInteger(duration) || duration <= 0) {
            details.push({field: 'duration_minutes', message: 'Must be a positive integer'});
        }
        if (typeof request.required_power_kw !== 'number' || !Number.isFinite(request.required_power_kw) || request.required_power_kw <= 0) {
            details.push({field: 'required_power_kw', message: 'Must be greater than zero'});
        }
        if (!allowedZones.length || allowedZones.some(zone => !DATACENTERS[zone]) || new Set(allowedZones).size !== allowedZones.length) {
            details.push({field: 'allowed_zones', message: 'Select unique supported zones'});
        }
        if (Number.isNaN(earliestStart.getTime()) || Number.isNaN(deadline.getTime()) || deadline < addMinutes(earliestStart, duration || 0)) {
            details.push({field: 'deadline', message: 'Must allow the full duration after earliest_start'});
        }
        const preferredZone = request.preferred_datacenter_id && DATACENTER_ZONES[request.preferred_datacenter_id];
        if (request.preferred_datacenter_id && (!preferredZone || !allowedZones.includes(preferredZone))) {
            details.push({field: 'preferred_datacenter_id', message: 'Datacenter must belong to allowed_zones'});
        }
        const baselineStart = request.baseline_start ? new Date(request.baseline_start) : earliestStart;
        const latestStart = addMinutes(deadline, -(duration || 0));
        if (Number.isNaN(baselineStart.getTime()) || baselineStart < earliestStart || baselineStart > latestStart) {
            details.push({field: 'baseline_start', message: 'Must be within the allowed execution window'});
        }
        if (details.length) {
            throw new MockApiError(422, 'invalid_request', 'Invalid recommendation request', details);
        }

        const targetZone = preferredZone || allowedZones[0];
        return {
            ...request,
            job_id: request.job_id.trim(),
            earliestStart,
            baselineStart,
            deadline,
            latestStart,
            targetZone,
            datacenter: DATACENTERS[targetZone]
        };
    }

    function hourlyCosts(context, start, pricesEstimated) {
        const prices = pricesEstimated ? ESTIMATED_PRICES : CONFIRMED_PRICES;
        const end = addMinutes(start, context.duration_minutes);
        const result = [];
        let hour = floorHour(start);
        let index = 0;

        while (hour < end) {
            const hourEnd = addMinutes(hour, 60);
            const occupiedStart = Math.max(start.getTime(), hour.getTime());
            const occupiedEnd = Math.min(end.getTime(), hourEnd.getTime());
            const minutes = Math.round((occupiedEnd - occupiedStart) / 60000);
            const price = prices[index % prices.length];
            const temperature = index % 5 === 4 ? null : round(context.datacenter.temperature - index * 0.3, 1);
            const cost = context.required_power_kw * context.datacenter.pue * price / 1000 * (minutes / 60);
            result.push({
                timestamp: hour.toISOString(),
                minutes,
                price_eur_per_mwh: price,
                temperature_c: temperature,
                pue: context.datacenter.pue,
                cost_eur: round(cost),
                price_is_estimated: pricesEstimated
            });
            hour = hourEnd;
            index += 1;
        }
        return result;
    }

    function recommendation(context, {id, start, pricesEstimated, baselineEstimated}) {
        const costs = hourlyCosts(context, start, pricesEstimated);
        const baselineCosts = hourlyCosts(context, context.baselineStart, baselineEstimated);
        const estimatedCost = round(costs.reduce((sum, point) => sum + point.cost_eur, 0));
        const baselineCost = round(baselineCosts.reduce((sum, point) => sum + point.cost_eur, 0));
        const savings = round(baselineCost - estimatedCost);
        return {
            recommendation_id: id,
            target_datacenter: context.datacenter.id,
            recommended_start: start.toISOString(),
            recommended_end: addMinutes(start, context.duration_minutes).toISOString(),
            estimated_cost_eur: estimatedCost,
            baseline_cost_eur: baselineCost,
            estimated_savings_eur: savings,
            estimated_savings_percent: baselineCost === 0 ? null : round(savings / baselineCost * 100, 5),
            is_fallback: pricesEstimated || baselineEstimated,
            hourly_costs: costs
        };
    }

    function createRecommendationResponse(request, scenario = 'combined') {
        if (scenario === '401') {
            throw new MockApiError(401, 'unauthorized', 'Bearer token is missing or invalid');
        }
        const context = requestContext(request);
        if (scenario === '422') {
            throw new MockApiError(422, 'invalid_request', 'Invalid recommendation request', [
                {field: 'preferred_datacenter_id', message: 'Unknown or unavailable datacenter'}
            ]);
        }
        if (scenario === '503') {
            throw new MockApiError(503, 'data_unavailable', 'Not enough price data to calculate a recommendation');
        }

        const confirmedStart = new Date(Math.min(ceilHour(context.earliestStart).getTime(), context.latestStart.getTime()));
        const fallbackStart = new Date(Math.min(addMinutes(confirmedStart, 2 * 60).getTime(), context.latestStart.getTime()));

        if (scenario === 'no_confirmed_window') {
            return {
                job_id: context.job_id,
                recommendations: [recommendation(context, {id: 102, start: fallbackStart, pricesEstimated: true, baselineEstimated: false})],
                reason: 'no_confirmed_window'
            };
        }
        if (scenario === 'baseline_estimated') {
            return {
                job_id: context.job_id,
                recommendations: [recommendation(context, {id: 103, start: confirmedStart, pricesEstimated: false, baselineEstimated: true})],
                reason: 'baseline_estimated'
            };
        }

        return {
            job_id: context.job_id,
            recommendations: [
                recommendation(context, {id: 101, start: confirmedStart, pricesEstimated: false, baselineEstimated: false}),
                recommendation(context, {id: 102, start: fallbackStart, pricesEstimated: true, baselineEstimated: false})
            ],
            reason: null
        };
    }

    const api = {createRecommendationResponse, MockApiError};
    globalScope.EcoGridMockApi = api;
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
