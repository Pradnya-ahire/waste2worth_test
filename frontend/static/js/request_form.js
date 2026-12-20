// Pickup request form: show/hide the fields of each material and keep the estimate up to date.
// (The server calculates the real estimate again when you submit - this is only a preview.)
(function () {
    var form = document.getElementById('request-form');
    if (!form) { return; }

    var rows = form.querySelectorAll('.material-row');
    var typeRadios = form.querySelectorAll('input[name="request_type"]');
    var totalText = document.getElementById('estimate-text');
    var noteText = document.getElementById('estimate-note');

    function isSell() {
        var checked = form.querySelector('input[name="request_type"]:checked');
        return !checked || checked.value === 'SELL';
    }

    function refresh() {
        var total = 0;
        var selling = isSell();
        rows.forEach(function (row) {
            var box = row.querySelector('.use-box');
            var fields = row.querySelector('.row-fields');
            var estimate = row.querySelector('.row-estimate');
            fields.hidden = !box.checked;
            row.classList.toggle('selected', box.checked);
            estimate.textContent = '';
            if (box.checked && selling) {
                var rate = parseFloat(row.dataset.rate);
                var qty = parseFloat(row.querySelector('input[type="number"]').value);
                if (rate > 0 && qty > 0) {
                    total += rate * qty;
                    estimate.textContent = '≈ ₹' + (rate * qty).toFixed(2);
                }
            }
        });
        if (selling) {
            totalText.textContent = '₹' + total.toFixed(2);
            noteText.textContent = 'Estimated value. The final amount depends on the actual weight collected.';
        } else {
            totalText.textContent = 'Donation';
            noteText.textContent = 'No payment is involved in a donation.';
        }
    }

    form.addEventListener('input', refresh);
    form.addEventListener('change', refresh);
    typeRadios.forEach(function (radio) { radio.addEventListener('change', refresh); });
    refresh();
})();
