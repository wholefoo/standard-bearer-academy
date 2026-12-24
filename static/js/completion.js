// Keep reflection responses on the page while the completion is saved.
const completionForm = document.querySelector('#lesson-progress form');
completionForm.addEventListener('submit', async event => {
    event.preventDefault();
    const button = completionForm.querySelector('button');
    const status = document.querySelector('#lesson-progress [role=status]');
    if (button.disabled) return;
    button.disabled = true;
    status.textContent = 'Saving…';
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
        const response = await fetch(completionForm.action, {
            method: 'POST', body: new FormData(completionForm),
            headers: {Accept: 'application/json'}, signal: controller.signal
        });
        const result = await response.json();
        if (response.ok && result.completed === true) {
            completionForm.hidden = true;
            status.textContent = '✓ Lesson completed';
        } else {
            status.textContent = result.error || 'Couldn’t confirm completion. Please try again.';
            button.disabled = [400, 401, 409].includes(response.status);
        }
    } catch {
        status.textContent = 'Couldn’t confirm completion. Please try again.';
        button.disabled = false;
    } finally {
        clearTimeout(timer);
    }
});
