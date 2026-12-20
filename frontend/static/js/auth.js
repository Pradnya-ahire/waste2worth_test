// Small usability helpers for the login / registration pages.
// (Server-side validation in forms.py is what actually enforces the rules.)
document.addEventListener('DOMContentLoaded', function () {

    // "Show / hide" button next to every password box
    document.querySelectorAll('input[type="password"]').forEach(function (input) {
        var button = document.createElement('button');
        button.type = 'button';
        button.textContent = 'Show';
        button.className = 'toggle-password';
        button.setAttribute('aria-label', 'Show or hide password');
        input.parentNode.style.position = 'relative';
        input.style.paddingRight = '64px';
        input.parentNode.insertBefore(button, input.nextSibling);
        button.addEventListener('click', function () {
            var hidden = input.type === 'password';
            input.type = hidden ? 'text' : 'password';
            button.textContent = hidden ? 'Hide' : 'Show';
        });
    });
});
