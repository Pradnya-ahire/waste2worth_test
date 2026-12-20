// Request tracking page: every 15 seconds ask the server for the latest status and
// reload the page if it changed, so the customer always sees the newest status.
(function () {
    var tracker = document.getElementById('tracker');
    if (!tracker || !window.fetch) { return; }

    var url = tracker.dataset.statusUrl;
    var knownStatus = tracker.dataset.current;
    var knownLogs = tracker.dataset.logs;

    setInterval(function () {
        fetch(url, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
            .then(function (response) { return response.ok ? response.json() : null; })
            .then(function (data) {
                if (data && (data.status !== knownStatus || String(data.log_count) !== knownLogs)) {
                    window.location.reload();
                }
            })
            .catch(function () { /* offline or server stopped: just try again next time */ });
    }, 15000);
})();
