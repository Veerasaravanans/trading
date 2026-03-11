/**
 * TradingView Lightweight Charts wrapper for VEERA'S COMMAND CENTER.
 * Handles candlestick chart + Hull MA overlay + BUY/SELL markers.
 */

let chart = null;
let candleSeries = null;
let hullMaSeries = null;

function initChart(containerId) {
    const container = document.getElementById(containerId);
    if (!container) return;

    // Clear existing
    container.innerHTML = '';

    chart = LightweightCharts.createChart(container, {
        width: container.clientWidth,
        height: container.clientHeight || 500,
        layout: {
            background: { type: 'solid', color: '#1c2128' },
            textColor: '#8b949e',
        },
        grid: {
            vertLines: { color: '#30363d' },
            horzLines: { color: '#30363d' },
        },
        crosshair: {
            mode: LightweightCharts.CrosshairMode.Normal,
        },
        rightPriceScale: {
            borderColor: '#30363d',
        },
        timeScale: {
            borderColor: '#30363d',
            timeVisible: true,
            secondsVisible: false,
        },
    });

    candleSeries = chart.addCandlestickSeries({
        upColor: '#00C853',
        downColor: '#D50000',
        borderDownColor: '#D50000',
        borderUpColor: '#00C853',
        wickDownColor: '#D50000',
        wickUpColor: '#00C853',
    });

    // Hull MA line — will be updated with colored segments
    hullMaSeries = chart.addLineSeries({
        color: '#00C853',
        lineWidth: 3,
        priceLineVisible: false,
        lastValueVisible: false,
    });

    // Resize handler
    const resizeObserver = new ResizeObserver(() => {
        chart.applyOptions({
            width: container.clientWidth,
            height: container.clientHeight || 500,
        });
    });
    resizeObserver.observe(container);

    return chart;
}

function updateChart(ohlcvData, hullMaData, signalPoints) {
    if (!candleSeries) return;

    // Set OHLCV data
    if (ohlcvData && ohlcvData.length > 0) {
        candleSeries.setData(ohlcvData);
    }

    // Set Hull MA data
    if (hullMaData && hullMaData.length > 0) {
        const lineData = hullMaData.map(d => ({
            time: d.time,
            value: d.value,
        }));
        hullMaSeries.setData(lineData);
    }

    // Set BUY/SELL markers
    if (signalPoints && signalPoints.length > 0) {
        const markers = signalPoints.map(sp => {
            // Parse time
            let time = sp.time;
            if (typeof time === 'string') {
                time = Math.floor(new Date(time).getTime() / 1000);
            }

            const isBuy = sp.type === 'BUY';
            const strength = sp.enabled > 0 ? (sp.score / sp.enabled) : 0;
            const isStrong = strength >= 0.8;

            return {
                time: time,
                position: isBuy ? 'belowBar' : 'aboveBar',
                color: isBuy ? '#00C853' : '#D50000',
                shape: isBuy ? 'arrowUp' : 'arrowDown',
                text: (isStrong ? 'STRONG ' : '') + sp.type + ' (' + sp.score + '/' + sp.enabled + ')',
                size: isStrong ? 2 : 1,
            };
        });

        candleSeries.setMarkers(markers);
    }

    // Fit content
    chart.timeScale().fitContent();
}

function clearChart() {
    if (candleSeries) candleSeries.setData([]);
    if (hullMaSeries) hullMaSeries.setData([]);
}
