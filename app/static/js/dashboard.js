/* Operations Dashboard: Real Chart.js telemetry, tactical map + USGS overlay, live polling, dispatch workflow */

(function () {
    let trendChart = null;
    let severityChart = null;
    let typeChart = null;
    let map = null;
    let incidentLayer = null;
    let usgsLayer = null;
    let showUsgs = false;
    let livePoll = true;
    let pollTimer = null;

    function initMap() {
        map = window.EOC.createMap('map', [20.5937, 78.9629], 5);
        incidentLayer = L.layerGroup().addTo(map);
        usgsLayer = L.layerGroup();
    }

    function initCharts(stats) {
        Chart.defaults.color = '#94a3b8';
        Chart.defaults.borderColor = 'rgba(148, 163, 184, 0.12)';

        trendChart = new Chart(document.getElementById('trendChart'), {
            type: 'line',
            data: {
                labels: stats.trend.labels,
                datasets: [
                    {
                        label: 'All Incidents',
                        data: stats.trend.total,
                        borderColor: '#06b6d4',
                        backgroundColor: 'rgba(6, 182, 212, 0.16)',
                        fill: true,
                        tension: 0.35
                    },
                    {
                        label: 'Critical & High',
                        data: stats.trend.urgent,
                        borderColor: '#ff3b5c',
                        backgroundColor: 'rgba(255, 59, 92, 0.12)',
                        fill: true,
                        tension: 0.35
                    }
                ]
            },
            options: {
                responsive: true,
                plugins: { legend: { position: 'top' } },
                scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
            }
        });

        severityChart = new Chart(document.getElementById('severityChart'), {
            type: 'doughnut',
            data: {
                labels: ['Critical', 'High', 'Medium', 'Low', 'Unknown'],
                datasets: [{
                    data: [stats.critical, stats.high, stats.medium, stats.low, stats.unknown],
                    backgroundColor: ['#ff3b5c', '#ff6b35', '#f59e0b', '#10b981', '#64748b'],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                cutout: '62%',
                plugins: { legend: { position: 'bottom' } }
            }
        });

        typeChart = new Chart(document.getElementById('typeChart'), {
            type: 'bar',
            data: {
                labels: stats.by_type.labels,
                datasets: [{
                    label: 'Incidents',
                    data: stats.by_type.counts,
                    backgroundColor: 'rgba(99, 102, 241, 0.72)',
                    borderColor: '#818cf8',
                    borderWidth: 1,
                    borderRadius: 6
                }]
            },
            options: {
                indexAxis: 'y',
                responsive: true,
                plugins: { legend: { display: false } },
                scales: { x: { beginAtZero: true, ticks: { precision: 0 } } }
            }
        });
    }

    function updateCharts(stats) {
        trendChart.data.labels = stats.trend.labels;
        trendChart.data.datasets[0].data = stats.trend.total;
        trendChart.data.datasets[1].data = stats.trend.urgent;
        trendChart.update();

        severityChart.data.datasets[0].data = [stats.critical, stats.high, stats.medium, stats.low, stats.unknown];
        severityChart.update();

        typeChart.data.labels = stats.by_type.labels;
        typeChart.data.datasets[0].data = stats.by_type.counts;
        typeChart.update();
    }

    function renderMarkers(markers, fit = false) {
        incidentLayer.clearLayers();
        const bounds = [];
        markers.forEach((m) => {
            if (m.lat === null || m.lon === null) return;
            const color = window.EOC.severityColor(m.severity);
            bounds.push([m.lat, m.lon]);
            L.circleMarker([m.lat, m.lon], {
                color,
                fillColor: color,
                fillOpacity: m.status === 'resolved' ? 0.35 : 0.8,
                radius: m.severity === 'Critical' ? 10 : 8,
                weight: 2
            })
            .addTo(incidentLayer)
            .bindPopup(`
                <b>#${m.id} ${window.EOC.escapeHtml(m.type)}</b><br>
                Severity: ${window.EOC.escapeHtml(m.severity)} (${m.risk_score}/100)<br>
                Status: ${window.EOC.escapeHtml(m.status)}<br>
                <a href="/incidents/${m.id}/">Open Command Brief →</a>
            `);
        });

        if (fit && bounds.length > 0) {
            map.fitBounds(bounds, { padding: [35, 35], maxZoom: 12 });
        }
    }

    function renderKpis(stats) {
        document.getElementById('kpi-total').textContent = stats.total;
        document.getElementById('kpi-24h').textContent = stats.last_24h;
        document.getElementById('kpi-urgent').textContent = stats.critical + stats.high;
        document.getElementById('kpi-crit-only').textContent = stats.critical;
        document.getElementById('kpi-high-only').textContent = stats.high;
        document.getElementById('kpi-dispatched').textContent = stats.status_counts.dispatched;
        document.getElementById('kpi-reported').textContent = stats.status_counts.reported;
        document.getElementById('kpi-verified').textContent = stats.status_counts.verified;
        document.getElementById('kpi-resolved').textContent = stats.status_counts.resolved;
        document.getElementById('kpi-risk').textContent = stats.avg_risk_score;
        document.getElementById('kpi-conf').textContent = stats.avg_confidence + '%';
        document.getElementById('kpi-latency').textContent = stats.avg_latency_ms;

        const urgentBanner = document.getElementById('urgent-alert-banner');
        const urgentCount = document.getElementById('urgent-active-count');
        if (urgentCount) urgentCount.textContent = stats.urgent_active;
        if (urgentBanner) urgentBanner.style.display = stats.urgent_active > 0 ? 'flex' : 'none';
    }

    function renderDispatchQueue(reports) {
        const tbody = document.getElementById('dispatch-tbody');
        const esc = window.EOC.escapeHtml;
        if (!reports.length) {
            tbody.innerHTML = '<tr><td colspan="7" class="muted">No incidents matching current filters.</td></tr>';
            return;
        }
        tbody.innerHTML = reports.map((r) => `
            <tr>
                <td class="mono">#${esc(r.id)}</td>
                <td>
                    <div style="font-weight:600;">${esc(r.disaster_type)}</div>
                    <div class="small muted">${esc(r.location_name || (r.latitude ? r.latitude.toFixed(3) + ', ' + r.longitude.toFixed(3) : 'No GPS'))}</div>
                </td>
                <td>
                    <span class="badge ${window.EOC.severityBadgeClass(r.severity)}">${esc(r.severity)}</span>
                    <span class="mono small muted" style="margin-left:0.35rem;">${esc(r.risk_score)}/100</span>
                </td>
                <td class="small muted">${esc(r.ai_provider)}</td>
                <td>
                    <select class="select status-select" data-id="${esc(r.id)}" style="padding:0.32rem 0.5rem;font-size:0.8rem;min-width:120px;">
                        <option value="reported" ${r.status === 'reported' ? 'selected' : ''}>Reported</option>
                        <option value="verified" ${r.status === 'verified' ? 'selected' : ''}>Verified</option>
                        <option value="dispatched" ${r.status === 'dispatched' ? 'selected' : ''}>Dispatched</option>
                        <option value="resolved" ${r.status === 'resolved' ? 'selected' : ''}>Resolved</option>
                    </select>
                </td>
                <td class="small muted mono">${window.EOC.timeAgo(r.created_at)}</td>
                <td>
                    <a href="/incidents/${esc(r.id)}/" class="btn btn-sm">Brief ↗</a>
                </td>
            </tr>
        `).join('');

        tbody.querySelectorAll('.status-select').forEach((sel) => {
            sel.addEventListener('change', async () => {
                const id = sel.getAttribute('data-id');
                try {
                    await window.EOC.fetchJson(`/api/incidents/${id}/status/`, {
                        method: 'PATCH',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ status: sel.value })
                    });
                    window.EOC.showToast(`Incident #${id} status updated to ${sel.value}`, 'success');
                    refreshDashboard(false);
                } catch (err) {
                    window.EOC.showToast(`Update failed: ${err.message}`, 'error');
                }
            });
        });
    }

    async function refreshDashboard(fitMap = false) {
        const days = document.getElementById('dash-days').value;
        const severity = document.getElementById('dash-severity').value;
        const dtype = document.getElementById('dash-type').value;
        try {
            const stats = await window.EOC.fetchJson(
                `/api/dashboard-stats/?days=${encodeURIComponent(days)}&severity=${encodeURIComponent(severity)}&disaster_type=${encodeURIComponent(dtype)}`
            );
            renderKpis(stats);
            updateCharts(stats);
            renderMarkers(stats.markers || [], fitMap);
            renderDispatchQueue(stats.recent_reports || []);
        } catch (err) {
            window.EOC.showToast(`Refresh failed: ${err.message}`, 'error');
        }
    }

    async function toggleUsgsLayer() {
        const btn = document.getElementById('toggle-usgs-btn');
        showUsgs = !showUsgs;
        if (!showUsgs) {
            map.removeLayer(usgsLayer);
            btn.textContent = 'Overlay Live USGS Quakes';
            return;
        }
        btn.textContent = 'Loading USGS...';
        try {
            const data = await window.EOC.fetchJson('/api/radar/');
            usgsLayer.clearLayers();
            const events = (data.earthquakes || {}).events || [];
            events.forEach((ev) => {
                L.circleMarker([ev.lat, ev.lon], {
                    color: '#f59e0b',
                    fillColor: '#f59e0b',
                    fillOpacity: 0.45,
                    radius: Math.max(5, ev.mag * 2.5)
                })
                .addTo(usgsLayer)
                .bindPopup(`<b>USGS M${ev.mag}</b><br>${window.EOC.escapeHtml(ev.place)}<br>Depth: ${ev.depth_km} km`);
            });
            usgsLayer.addTo(map);
            btn.textContent = `USGS Active (${events.length})`;
        } catch {
            showUsgs = false;
            btn.textContent = 'Overlay Live USGS Quakes';
            window.EOC.showToast('USGS live feed unreachable offline', 'error');
        }
    }

    function startPolling() {
        if (pollTimer) clearInterval(pollTimer);
        if (livePoll) {
            pollTimer = setInterval(() => refreshDashboard(false), 15000);
        }
    }

    document.addEventListener('DOMContentLoaded', () => {
        const initialStats = JSON.parse(document.getElementById('initial-dashboard-stats').textContent);
        initMap();
        initCharts(initialStats);
        renderMarkers(initialStats.markers || [], true);
        renderDispatchQueue(initialStats.recent_reports || []);

        ['dash-days', 'dash-severity', 'dash-type'].forEach((id) => {
            document.getElementById(id).addEventListener('change', () => refreshDashboard(true));
        });

        document.getElementById('fit-markers-btn').addEventListener('click', () => refreshDashboard(true));
        document.getElementById('toggle-usgs-btn').addEventListener('click', toggleUsgsLayer);

        const liveBtn = document.getElementById('live-poll-btn');
        liveBtn.addEventListener('click', () => {
            livePoll = !livePoll;
            liveBtn.textContent = livePoll ? 'Live Poll: 15s' : 'Live Poll: Paused';
            startPolling();
        });

        const retriageBtn = document.getElementById('retriage-legacy-btn');
        if (retriageBtn) {
            retriageBtn.addEventListener('click', async () => {
                retriageBtn.disabled = true;
                retriageBtn.textContent = 'Upgrading...';
                try {
                    const res = await window.EOC.fetchJson('/api/incidents/retriage-unknown/', { method: 'POST' });
                    window.EOC.showToast(`Upgraded ${res.upgraded_count} legacy reports`, 'success');
                    const banner = document.getElementById('legacy-banner');
                    if (banner) banner.style.display = 'none';
                    refreshDashboard(false);
                } catch (err) {
                    window.EOC.showToast(`Upgrade failed: ${err.message}`, 'error');
                    retriageBtn.disabled = false;
                }
            });
        }

        startPolling();
    });
})();
