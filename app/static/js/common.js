/* Shared utilities: CSRF, XSS-safe escaping, clock, AI health bar, toasts, and SOS modal */

(function () {
    window.EOC = {
        getCookie(name) {
            const cookies = document.cookie ? document.cookie.split(';') : [];
            for (const c of cookies) {
                const trimmed = c.trim();
                if (trimmed.startsWith(name + '=')) {
                    return decodeURIComponent(trimmed.substring(name.length + 1));
                }
            }
            return '';
        },

        escapeHtml(str) {
            if (str === null || str === undefined) return '';
            return String(str)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#39;');
        },

        severityBadgeClass(sev) {
            const s = (sev || '').toLowerCase();
            if (s === 'critical') return 'badge-critical';
            if (s === 'high') return 'badge-high';
            if (s === 'medium') return 'badge-medium';
            if (s === 'low') return 'badge-low';
            return 'badge-unknown';
        },

        severityColor(sev) {
            const s = (sev || '').toLowerCase();
            if (s === 'critical') return '#ff3b5c';
            if (s === 'high') return '#ff6b35';
            if (s === 'medium') return '#f59e0b';
            if (s === 'low') return '#10b981';
            return '#64748b';
        },

        disasterImageUrl(dtype) {
            const d = (dtype || '').toLowerCase();
            if (d.includes('flood') || d.includes('tsunami')) return '/static/img/disaster_flood.jpg';
            if (d.includes('earthquake') || d.includes('collapse')) return '/static/img/disaster_earthquake.jpg';
            if (d.includes('fire')) return '/static/img/disaster_fire.jpg';
            if (d.includes('cyclone') || d.includes('storm') || d.includes('thunder')) return '/static/img/disaster_cyclone.jpg';
            if (d.includes('landslide') || d.includes('mudslide')) return '/static/img/disaster_landslide.jpg';
            if (d.includes('chemical') || d.includes('hazmat')) return '/static/img/disaster_hazmat.jpg';
            return '/static/img/hero_disaster_bg.jpg';
        },

        timeAgo(isoString) {
            if (!isoString) return 'Just now';
            const dt = new Date(isoString);
            if (isNaN(dt.getTime())) return isoString;
            const secs = Math.floor((Date.now() - dt.getTime()) / 1000);
            if (secs < 60) return 'Just now';
            const mins = Math.floor(secs / 60);
            if (mins < 60) return `${mins}m ago`;
            const hrs = Math.floor(mins / 60);
            if (hrs < 24) return `${hrs}h ago`;
            const days = Math.floor(hrs / 24);
            return `${days}d ago`;
        },

        showToast(message, type = 'info') {
            const container = document.getElementById('toast-container');
            if (!container) return;
            const el = document.createElement('div');
            el.className = `toast ${type}`;
            el.textContent = message;
            container.appendChild(el);
            setTimeout(() => {
                el.style.opacity = '0';
                el.style.transition = 'opacity 0.25s';
                setTimeout(() => el.remove(), 260);
            }, 3400);
        },

        async fetchJson(url, options = {}) {
            const headers = Object.assign({}, options.headers || {});
            const method = (options.method || 'GET').toUpperCase();
            if (['POST', 'PATCH', 'PUT', 'DELETE'].includes(method)) {
                headers['X-CSRFToken'] = this.getCookie('csrftoken');
            }
            const resp = await fetch(url, { ...options, headers });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) {
                throw new Error(data.error || `HTTP ${resp.status}`);
            }
            return data;
        },

        createMap(elementId, center = [20.5937, 78.9629], zoom = 5) {
            const map = L.map(elementId, { zoomControl: true }).setView(center, zoom);

            const streetLayer = L.tileLayer(
                'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
                {
                    maxZoom: 19,
                    attribution: '&copy; Esri, HERE, Garmin, OpenStreetMap contributors'
                }
            );
            const satelliteLayer = L.tileLayer(
                'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
                {
                    maxZoom: 19,
                    attribution: '&copy; Esri World Imagery'
                }
            );
            const darkBase = L.tileLayer(
                'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
                {
                    maxZoom: 16,
                    attribution: '&copy; Esri Dark Canvas'
                }
            );
            const darkLabels = L.tileLayer(
                'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}',
                {
                    maxZoom: 16
                }
            );
            const darkLayer = L.layerGroup([darkBase, darkLabels]);
            const topoLayer = L.tileLayer(
                'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png',
                {
                    maxZoom: 17,
                    attribution: '&copy; OpenStreetMap &copy; OpenTopoMap'
                }
            );
            const relayLayer = L.tileLayer('/api/tiles/street/{z}/{x}/{y}.png', {
                maxZoom: 19,
                attribution: '&copy; Esri / OpenStreetMap Relay'
            });

            let errCount = 0;
            let switchedToRelay = false;
            streetLayer.on('tileerror', () => {
                errCount += 1;
                if (errCount >= 3 && !switchedToRelay) {
                    switchedToRelay = true;
                    if (map.hasLayer(streetLayer)) {
                        map.removeLayer(streetLayer);
                        relayLayer.addTo(map);
                    }
                }
            });

            streetLayer.addTo(map);
            L.control.layers(
                {
                    'Street Map': streetLayer,
                    'Satellite Aerial': satelliteLayer,
                    'Tactical Dark': darkLayer,
                    'Topographic': topoLayer,
                    'Server Relay': relayLayer
                },
                null,
                { position: 'topright', collapsed: true }
            ).addTo(map);

            return map;
        }
    };

    function updateClock() {
        const el = document.getElementById('eoc-clock');
        if (!el) return;
        const now = new Date();
        el.textContent = now.toISOString().slice(11, 19) + ' UTC';
    }

    async function refreshSystemStatus() {
        const pill = document.getElementById('engine-health-pill');
        if (!pill) return;
        try {
            const data = await window.EOC.fetchJson('/api/health/');
            const eng = data.engines || {};
            const dot = pill.querySelector('.dot');
            const label = pill.querySelector('.pill-label');
            if (eng.gemini_configured && eng.ollama_online) {
                dot.className = 'dot online';
                label.textContent = 'Hybrid AI: Cloud + Local';
            } else if (eng.gemini_configured) {
                dot.className = 'dot online';
                label.textContent = 'Cloud AI + Offline Ready';
            } else if (eng.ollama_online) {
                dot.className = 'dot online';
                label.textContent = 'Local Ollama + Offline Ready';
            } else {
                dot.className = 'dot warn';
                label.textContent = 'Offline Triage Active';
            }
        } catch {
            // Keep default label quietly
        }
    }

    function initSosModal() {
        const openBtn = document.getElementById('open-sos-btn');
        const modal = document.getElementById('sos-modal');
        const closeBtn = document.getElementById('close-sos-btn');
        if (!openBtn || !modal) return;

        const sosGpsText = document.getElementById('sos-gps-text');
        const sosSmsBtn = document.getElementById('sos-sms-link');
        const sosWaBtn = document.getElementById('sos-wa-link');
        const copySosBtn = document.getElementById('copy-sos-btn');

        let currentSosMessage = 'SOS EMERGENCY: I need immediate assistance. Please send rescue services.';

        function setSosCoords(lat, lon) {
            const mapsUrl = `https://maps.google.com/?q=${lat.toFixed(5)},${lon.toFixed(5)}`;
            currentSosMessage = `SOS EMERGENCY! Need immediate help at GPS ${lat.toFixed(5)}, ${lon.toFixed(5)} (${mapsUrl})`;
            if (sosGpsText) {
                sosGpsText.textContent = `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
            }
            if (sosSmsBtn) sosSmsBtn.href = `sms:?body=${encodeURIComponent(currentSosMessage)}`;
            if (sosWaBtn) sosWaBtn.href = `https://wa.me/?text=${encodeURIComponent(currentSosMessage)}`;
        }

        openBtn.addEventListener('click', () => {
            modal.classList.add('open');
            const latEl = document.getElementById('lat');
            const lonEl = document.getElementById('lon');
            if (latEl && lonEl && latEl.value && lonEl.value) {
                setSosCoords(parseFloat(latEl.value), parseFloat(lonEl.value));
            } else if (navigator.geolocation) {
                navigator.geolocation.getCurrentPosition(
                    (pos) => setSosCoords(pos.coords.latitude, pos.coords.longitude),
                    () => {
                        if (sosGpsText) sosGpsText.textContent = 'GPS unavailable — enter landmark manually';
                    },
                    { timeout: 4000 }
                );
            }
        });

        if (closeBtn) {
            closeBtn.addEventListener('click', () => modal.classList.remove('open'));
        }
        modal.addEventListener('click', (e) => {
            if (e.target === modal) modal.classList.remove('open');
        });

        if (copySosBtn) {
            copySosBtn.addEventListener('click', async () => {
                try {
                    await navigator.clipboard.writeText(currentSosMessage);
                    window.EOC.showToast('SOS message + GPS copied to clipboard', 'success');
                } catch {
                    window.EOC.showToast(currentSosMessage, 'info');
                }
            });
        }

        // First-aid quick protocol tabs inside SOS modal
        modal.querySelectorAll('[data-sos-tab]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const target = btn.getAttribute('data-sos-tab');
                modal.querySelectorAll('[data-sos-panel]').forEach((panel) => {
                    panel.style.display = panel.getAttribute('data-sos-panel') === target ? 'block' : 'none';
                });
            });
        });
    }

    function initSpotlightEffects() {
        document.querySelectorAll('.panel, .kpi-card').forEach((card) => {
            card.addEventListener('pointermove', (e) => {
                const rect = card.getBoundingClientRect();
                card.style.setProperty('--mx', `${e.clientX - rect.left}px`);
                card.style.setProperty('--my', `${e.clientY - rect.top}px`);
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        updateClock();
        setInterval(updateClock, 1000);
        refreshSystemStatus();
        initSosModal();
        initSpotlightEffects();
    });
})();
