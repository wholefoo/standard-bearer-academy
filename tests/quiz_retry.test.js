// Run with node --test tests/quiz_retry.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync(`${__dirname}/../templates/quiz.html`, 'utf8');
const script = html.split('<script>')[1].split('</script>')[0]
    .replace('{{ questions|length }}', '2');
const grade = {
    total: 2, score: 2, percentage: 100, saved: true,
    results: [1, 2].map(id => ({id, correct: true, user_answer: id - 1,
        correct_answer: id - 1, explanation: 'Well done'})),
};

for (const [scenario, failure] of Object.entries({
    'connection lost': () => Promise.reject(new TypeError('offline')),
    'HTTP error even with a valid body': () => Response.json(grade, {status: 503}),
    'invalid JSON': () => new Response('broken'),
    'missing question result': () => Response.json({...grade, results: [grade.results[0], null]}),
})) {
    test(`retry without reselecting answers after ${scenario}`, async () => {
        const element = () => ({style: {}, classList: new Set(), scrollIntoView() {}});
        const nodes = Object.fromEntries([...html.matchAll(/ id="(\w+)"/g)].map(m => [m[1], element()]));
        const button = nodes.submitQuiz;
        button.addEventListener = (event, handler) => { button[event] = handler; };
        const cards = {};
        const selections = {};
        for (const id of [1, 2]) {
            const options = [0, 1].map(index => {
                const input = {value: String(index), checked: index === id - 1, disabled: false};
                if (input.checked) selections[`input[name="q${id}"]:checked`] = input;
                return {...element(), querySelector: () => input};
            });
            cards[`[data-question-id="${id}"]`] = {querySelectorAll: () => options};
            nodes[`explanation-${id}`] = element();
        }
        nodes.quizForm.querySelector = selector => selections[selector]?.checked && selections[selector];
        const requests = [];
        vm.runInNewContext(script, {
            document: {getElementById: id => nodes[id], querySelector: selector => cards[selector]},
            async fetch(url, options) {
                requests.push(JSON.parse(options.body));
                return requests.length === 1 ? failure() : Response.json(grade);
            },
        });

        await button.click();
        assert.equal(nodes.submissionError.hidden, false);
        assert.equal(button.disabled, false);
        assert.equal(button.textContent, 'Submit Quiz');
        assert.notEqual(button.style.display, 'none');
        assert.equal(nodes.resultsBox.classList.has('show'), false);
        for (const input of Object.values(selections)) {
            assert.ok(input.checked && !input.disabled);
        }

        await button.click();
        assert.deepEqual(requests[0].answers, {'1': 0, '2': 1});
        assert.deepEqual(requests[1], requests[0]);
        assert.equal(nodes.submissionError.hidden, true);
        assert.equal(button.style.display, 'none');
        assert.ok(nodes.resultsBox.classList.has('show'));
        assert.equal(nodes.scoreDisplay.textContent, '100%');
    });
}
