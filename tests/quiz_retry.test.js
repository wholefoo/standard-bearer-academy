// Run with node --test tests/quiz_retry.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');

const html = fs.readFileSync(`${__dirname}/../templates/quiz.html`, 'utf8');
const script = html.split('<script>')[1].split('</script>')[0]
    // The Flask quiz uses the default contents of the template blocks.
    .replace(/{% (?:block \w+|endblock) %}/g, '')
    .replace('{{ questions|length }}', '2');
const grade = {
    total: 2, score: 2, percentage: 100, saved: true,
    results: [1, 2].map(id => ({id, correct: true, user_answer: id - 1,
        correct_answer: id - 1, explanation: 'Well done'})),
};

const stalled = () => new Promise(() => {});
test('quiz results are a labelled region outside the regular tab order', () => {
    const summary = html.match(/<div[^>]*id="resultsBox"[^>]*>/)[0];
    assert.match(summary, /role="region"/);
    assert.match(summary, /aria-label="Quiz results"/);
    assert.match(summary, /tabindex="-1"/);
    assert.match(html, /id="saveWarning"[^>]*>\s*<strong>Your score was not saved\.<\/strong> Write it down/);
});

function quizPage(respond, total = 2, matchMedia) {
    const element = () => ({
        style: {}, classList: new Set(),
        scrollIntoView() { this.scrolled = true; },
        setAttribute(name, value) { this[name] = value; },
        addEventListener(event, handler) { this[event] = handler; },
    });
    const nodes = Object.fromEntries([...html.matchAll(/ id="(\w+)"[^>]*>/g)]
        .map(m => [m[1], {...element(), hidden: /\bhidden\b/.test(m[0])}]));
    const focused = [];
    nodes.resultsBox.focus = function() {
        focused.push({
            visible: this.classList.has('show'),
            description: this['aria-describedby'],
            score: nodes.scoreDisplay.textContent,
            fraction: nodes.scoreFraction.textContent,
            warningHidden: nodes.saveWarning.hidden,
        });
    };
    const button = nodes.submitQuiz;
    const cards = {};
    const groups = {};
    for (let id = 1; id <= total; id++) {
        const inputs = groups[id] = [0, 1].map(index => ({
            value: String(index), checked: index === (id - 1) % 2, disabled: false,
            click() {
                if (!this.disabled) inputs.forEach(input => input.checked = input === this);
            },
        }));
        const options = inputs.map(input => ({...element(), querySelector: () => input}));
        cards[`[data-question-id="${id}"]`] = {
            ...element(),
            appendChild(child) { child.parentElement = this; },
            focus() { focused.push(id); },
            dataset: {questionId: String(id)},
            querySelector: () => inputs.find(input => input.checked),
            querySelectorAll: () => options,
        };
        nodes[`explanation-${id}`] = element();
    }
    const radios = Object.values(groups).flat();
    nodes.quizForm.querySelectorAll = selector => {
        if (selector === '.question-card') return Object.values(cards);
        assert.equal(selector, 'input[type="radio"]');
        return radios;
    };
    const checked = () => Object.fromEntries(Object.entries(groups).map(([id, inputs]) =>
        [id, Number(inputs.find(input => input.checked).value)]));
    nodes.quizForm.addEventListener = () => {};
    const requests = [];
    const signals = [];
    const page = {
        crypto, AbortController, setTimeout, clearTimeout, matchMedia,
        document: {getElementById: id => nodes[id], querySelector: selector => cards[selector]},
        async fetch(url, options) {
            signals.push(options.signal);
            requests.push(JSON.parse(options.body));
            return respond(requests.length);
        },
    };
    vm.runInNewContext(script.replace('totalQuestions = 2', `totalQuestions = ${total}`), {...page});

    return {nodes, button, focused, groups, radios, checked, signals, requests, page};
}

for (const [reduceMotion, behavior] of [[true, 'instant'], [false, 'smooth']]) {
    test(`results keep summary focus with ${behavior} scrolling`, async () => {
        const {nodes, button, focused} = quizPage(() => Response.json(grade), 2, query => {
            assert.equal(query, '(prefers-reduced-motion: reduce)');
            return {matches: reduceMotion};
        });
        const scrolls = [];
        nodes.resultsBox.scrollIntoView = options => scrolls.push(options.behavior);
        await button.click();
        assert.equal(focused.length, 1);
        assert.equal(focused[0].visible, true);
        assert.equal(focused[0].score, '100%');
        assert.deepEqual(scrolls, [behavior]);
    });
}

test('perfect scores leave missed-question controls hidden', async () => {
    const {nodes, button, focused} = quizPage(() => Response.json(grade));
    await button.click();
    assert.equal(focused[0].score, '100%');
    assert.equal(nodes.reviewAction.hidden, true);
    assert.equal(nodes.reviewNavigation.hidden, true);
});

test('review focuses missed explanations in quiz order and returns to unsaved results', async () => {
    for (const id of ['reviewMissed', 'nextMissed', 'previousMissed', 'backToResults']) {
        assert.match(html, new RegExp(`<button type="button"[^>]*id="${id}">`));
    }
    const results = [4, 3, 2, 1].map(id => ({
        id, user_answer: (id - 1) % 2, correct_answer: 0, correct: id % 2 === 1,
        explanation: `Feedback ${id}`,
    }));
    const {nodes, button, focused, requests, radios, checked} = quizPage(() =>
        Response.json({total: 4, score: 2, percentage: 50, saved: false, results}), 4);
    await button.click();
    assert.equal(focused[0].score, '50%');
    assert.equal(nodes.reviewAction.hidden, false);
    assert.equal(nodes.reviewNavigation.hidden, true);

    function checkQuestion(id) {
        assert.equal(focused.at(-1), id);
        const card = nodes.reviewNavigation.parentElement;
        assert.equal(card.dataset.questionId, String(id));
        assert.equal(card.tabIndex, -1);
        assert.equal(card.scrolled, true);
        assert.equal(card['aria-labelledby'], `prompt-${id}`);
        assert.equal(card['aria-describedby'], `explanation-${id}`);
        assert.equal(nodes[`explanation-${id}`].textContent, `✗ Incorrect. Feedback ${id}`);
        assert.equal(nodes.reviewNavigation.hidden, false);
        assert.equal(nodes.previousMissedAction.hidden, id === 2);
        assert.equal(nodes.nextMissedAction.hidden, id === 4);
    }
    nodes.reviewMissed.click();
    checkQuestion(2);
    nodes.nextMissed.click();
    checkQuestion(4);
    nodes.previousMissed.click();
    checkQuestion(2);
    nodes.backToResults.click();
    assert.deepEqual(focused.at(-1), focused[0]);
    assert.equal(nodes.reviewNavigation.hidden, true);
    assert.equal(nodes.saveWarning.hidden, false);
    assert.equal(nodes.retrySaveActions.hidden, false);
    assert.equal(requests.length, 1);
    assert.deepEqual(checked(), requests[0].answers);
    assert.ok(radios.every(input => input.disabled));
});

test('rapid submit clicks keep one request and lock controls until grading settles', async () => {
    const response = Promise.withResolvers();
    const body = Promise.withResolvers();
    const {nodes, button, radios, requests, focused} = quizPage(() => response.promise);

    function checkPending() {
        assert.equal(requests.length, 1);
        assert.equal(button.disabled, true);
        assert.equal(button.textContent, 'Submitting…');
        assert.ok(radios.every(input => input.disabled));
        assert.equal(nodes.resultsBox.classList.has('show'), false);
        assert.equal(nodes.submissionError.hidden, true);
    }

    const pending = button.click();
    checkPending();
    // The harness calls the handler directly, even when the button is disabled.
    button.click();
    button.click();
    checkPending();

    response.resolve({ok: true, json: () => body.promise});
    await new Promise(resolve => setImmediate(resolve));
    checkPending();
    button.click();
    checkPending();

    body.resolve(grade);
    await pending;
    assert.equal(requests.length, 1);
    assert.equal(button.style.display, 'none');
    assert.ok(radios.every(input => input.disabled));
    assert.equal(nodes.scoreDisplay.textContent, '100%');
    assert.equal(focused.length, 1);
});

for (const saved of [undefined, null, 0, 1, 'true', 'false', {}, []]) {
    test('unconfirmed save offers retry for saved=' + JSON.stringify(saved), async () => {
        // Response.json omits the property when its value is undefined.
        const {nodes, button, requests} = quizPage(count =>
            Response.json(count === 1 ? {...grade, saved} : grade));
        await button.click();
        assert.equal(nodes.scoreDisplay.textContent, '100%');
        assert.equal(nodes.saveWarning.hidden, false);
        assert.match(nodes.resultsBox['aria-describedby'], /saveWarning/);
        assert.equal(nodes.retrySaveActions.hidden, false);
        await nodes.retrySave.click();
        assert.equal(requests.length, 2);
        assert.deepEqual(requests[1], requests[0]);
        assert.equal(nodes.saveWarning.hidden, true);
        assert.equal(nodes.retrySaveActions.hidden, true);
        assert.equal(nodes.saveStatus.textContent, 'Your score was saved.');
    });
}

test('retry save keeps feedback and sends one original attempt until saving recovers', async () => {
    const recovered = Promise.withResolvers();
    const {nodes, button, focused, radios, requests} = quizPage(count => {
        if (count === 2) throw new TypeError('offline');
        if (count === 4) return recovered.promise;
        return Response.json({...grade, saved: false});
    });
    await button.click();
    const retry = nodes.retrySave;
    function checkFeedback() {
        assert.ok(nodes.resultsBox.classList.has('show'));
        assert.equal(nodes.scoreDisplay.textContent, '100%');
        assert.equal(nodes.scoreFraction.textContent, '2 out of 2 correct');
        assert.ok(nodes['explanation-1'].classList.has('show'));
        assert.match(nodes['explanation-1'].textContent, /Well done/);
        assert.ok(radios.every(input => input.disabled));
        assert.equal(button.style.display, 'none');
        assert.equal(nodes.submissionError.hidden, true);
        assert.equal(focused.length, 1);
    }
    assert.equal(nodes.retrySaveActions.hidden, false);
    assert.ok(requests[0].attempt_id);
    // Saving must use the submission snapshot, not read the form again.
    radios[0].value = '1';
    for (let count = 2; count <= 3; count++) {
        await retry.click();
        assert.equal(requests.length, count);
        assert.equal(nodes.saveWarning.hidden, false);
        assert.equal(nodes.retrySaveActions.hidden, false);
        assert.equal(retry.disabled, false);
        assert.match(nodes.saveStatus.textContent, /try again/);
        checkFeedback();
    }
    const pending = retry.click();
    retry.click();
    assert.equal(requests.length, 4);
    assert.equal(retry.disabled, true);
    assert.equal(nodes.saveStatus.textContent, 'Saving…');
    checkFeedback();
    recovered.resolve(Response.json(grade));
    await pending;
    checkFeedback();
    assert.equal(nodes.saveWarning.hidden, true);
    assert.equal(nodes.retrySaveActions.hidden, true);
    assert.equal(nodes.saveStatus.textContent, 'Your score was saved.');
    assert.equal(nodes.resultsBox['aria-describedby'], 'scoreDisplay scoreFraction saveStatus');
    await retry.click();
    assert.equal(requests.length, 4);
    for (const request of requests) assert.deepEqual(request, requests[0]);
});

test('edited retries get a distinct attempt ID and restoring answers reuses the original', async () => {
    const {nodes, button, groups, requests} = quizPage(count => {
        if (count <= 2) throw new TypeError('offline');
        return Response.json(grade);
    });

    await button.click();
    assert.equal(nodes.submissionError.hidden, false);
    assert.deepEqual(requests[0].answers, {'1': 0, '2': 1});
    assert.ok(requests[0].attempt_id);

    groups[2][0].click();
    await button.click();
    assert.equal(nodes.submissionError.hidden, false);
    assert.deepEqual(requests[1].answers, {'1': 0, '2': 0});
    assert.ok(requests[1].attempt_id);
    assert.notEqual(requests[1].attempt_id, requests[0].attempt_id);

    groups[2][1].click();
    await button.click();
    assert.equal(requests.length, 3);
    assert.deepEqual(requests[2], requests[0]);
    assert.equal(nodes.submissionError.hidden, true);
    assert.ok(nodes.resultsBox.classList.has('show'));
});

test('a late grade after timeout cannot replace manual retry feedback', async t => {
    t.mock.timers.enable({apis: ['setTimeout']});
    const late = Promise.withResolvers();
    const retryGrade = {
        total: 2, score: 1, percentage: 50, saved: false,
        results: [
            {...grade.results[0], explanation: 'Good start'},
            {...grade.results[1], user_answer: 0, correct: false, explanation: 'Review question two'},
        ],
    };
    const {nodes, button, groups, signals, focused} = quizPage(count =>
        count === 1 ? late.promise : Response.json(retryGrade));

    const first = button.click();
    t.mock.timers.tick(15000);
    await first;
    assert.ok(signals[0].aborted);
    assert.equal(nodes.submissionError.hidden, false);
    assert.equal(button.disabled, false);

    groups[2][0].click();
    await button.click();
    function checkRetryFeedback() {
        assert.equal(nodes.submissionError.hidden, true);
        assert.ok(nodes.resultsBox.classList.has('show'));
        assert.equal(nodes.scoreDisplay.textContent, '50%');
        assert.equal(nodes.scoreFraction.textContent, '1 out of 2 correct');
        for (const {id, explanation} of retryGrade.results) {
            const feedback = nodes[`explanation-${id}`];
            assert.ok(feedback.classList.has('show'));
            assert.ok(feedback.textContent.includes(explanation));
        }
        assert.equal(nodes.saveWarning.hidden, false);
        assert.equal(nodes.retrySaveActions.hidden, false);
        assert.equal(nodes.resultsBox['aria-describedby'], 'scoreDisplay scoreFraction saveWarning');
        assert.equal(focused.length, 1);
    }
    checkRetryFeedback();

    // Ignore abort and let the original saved 100% response finish processing.
    late.resolve(Response.json(grade));
    await new Promise(resolve => setImmediate(resolve));
    checkRetryFeedback();
});

for (const [score, percentage] of [[1, 12], [3, 38]]) {
    test(`rounds ${score}/8 to ${percentage}% like the server`, async () => {
        const results = Array.from({length: 8}, (_, i) => ({
            id: i + 1, correct: i < score, user_answer: i % 2,
            correct_answer: i < score ? i % 2 : 1 - i % 2, explanation: '',
        }));
        const {nodes, button} = quizPage(count => Response.json({
            total: 8, score, results, saved: true,
            percentage: count === 1 ? (score === 1 ? 13 : 37) : percentage,
        }), 8);
        await button.click();
        assert.equal(nodes.submissionError.hidden, false);
        assert.equal(nodes.resultsBox.classList.has('show'), false);
        await button.click();
        assert.equal(nodes.scoreDisplay.textContent, `${percentage}%`);
        assert.equal(nodes.resultsBox.classList.has('show'), true);
    });
}

for (const [scenario, failure] of Object.entries({
    'grading never responds': stalled,
    'grade download never finishes': () => ({ok: true, json: stalled}),
    'connection lost': () => Promise.reject(new TypeError('offline')),
    'HTTP error even with a valid body': () => Response.json(grade, {status: 503}),
    'invalid JSON': () => new Response('broken'),
    'missing question result': () => Response.json({...grade, results: [grade.results[0], null]}),
    'different answers marked correct': () => Response.json({...grade,
        results: [grade.results[0], {...grade.results[1], correct_answer: 0}]}),
    'matching answers marked incorrect': () => Response.json({...grade, score: 1, percentage: 50,
        results: [grade.results[0], {...grade.results[1], correct: false}]}),
    ...Object.fromEntries([-1, 2].map(index => [`unavailable correct option ${index}`, () =>
        Response.json({...grade, score: 1, percentage: 50,
            results: [grade.results[0], {...grade.results[1], correct: false, correct_answer: index}]})])),
    'score contradicts correct results': () => Response.json({...grade, score: 1, percentage: 50}),
    'negative score': () => Response.json({...grade, score: -1}),
    'score exceeds total': () => Response.json({...grade, score: 3}),
    'percentage contradicts score': () => Response.json({...grade, percentage: 99}),
    'negative percentage': () => Response.json({...grade, percentage: -1}),
    'percentage exceeds 100': () => Response.json({...grade, percentage: 101}),
})) {
    test(`retry without reselecting answers after ${scenario}`, async t => {
        t.mock.timers.enable({apis: ['setTimeout']});
        const delayedGrade = Promise.withResolvers();
        const {nodes, button, focused, groups, radios, checked, signals, requests, page} = quizPage(count => {
            if (count === 1) return failure();
            if (count === 2) return delayedGrade.promise;
            return Response.json({...grade, saved: false});
        });

        const timesOut = ['grading never responds', 'grade download never finishes'].includes(scenario);
        const first = button.click();
        if (timesOut) {
            // Let a received response reach json() before time advances.
            await new Promise(setImmediate);
            t.mock.timers.tick(14999);
            assert.equal(signals[0].aborted, false);
            assert.equal(button.disabled, true);
            t.mock.timers.tick(1);
            assert.equal(signals[0].aborted, true);
        }
        await first;
        t.mock.timers.tick(30000);
        assert.equal(requests.length, 1);
        assert.equal(signals[0].aborted, timesOut);
        assert.equal(nodes.submissionError.hidden, false);
        assert.equal(button.disabled, false);
        assert.equal(button.textContent, 'Submit Quiz');
        assert.notEqual(button.style.display, 'none');
        assert.equal(nodes.resultsBox.classList.has('show'), false);
        assert.equal(nodes.scoreDisplay.textContent, undefined);
        assert.equal(nodes.scoreFraction.textContent, undefined);
        for (const {id} of grade.results) {
            assert.equal(nodes[`explanation-${id}`].classList.has('show'), false);
            const card = page.document.querySelector(`[data-question-id="${id}"]`);
            for (const option of card.querySelectorAll('.option-label')) {
                assert.ok(!option.classList.has('correct') && !option.classList.has('incorrect'));
            }
        }
        assert.ok(radios.every(input => !input.disabled));
        assert.deepEqual(checked(), requests[0].answers);

        const pending = button.click();
        assert.deepEqual(focused, []);
        assert.ok(radios.every(input => input.disabled));
        groups[1][1].click();
        groups[2][0].click();
        assert.deepEqual(checked(), requests[1].answers);
        delayedGrade.resolve(Response.json(grade));
        await pending;
        t.mock.timers.tick(15000);
        assert.equal(signals[1].aborted, false);
        assert.ok(radios.every(input => input.disabled));
        assert.deepEqual(checked(), Object.fromEntries(grade.results.map(r => [r.id, r.user_answer])));
        assert.deepEqual(requests[0].answers, {'1': 0, '2': 1});
        assert.ok(requests[0].attempt_id);
        assert.deepEqual(requests[1], requests[0]);
        assert.equal(nodes.submissionError.hidden, true);
        assert.equal(button.style.display, 'none');
        assert.ok(nodes.resultsBox.classList.has('show'));
        const savedSummary = {
            visible: true, description: 'scoreDisplay scoreFraction',
            score: '100%', fraction: '2 out of 2 correct', warningHidden: true,
        };
        assert.deepEqual(focused, [savedSummary]);

        // Try Again loads the same template in a fresh document.
        assert.match(html, /href="\/quiz\/{{ grade }}\/{{ subject }}"[^>]*>Try Again/);
        button.disabled = false;
        vm.runInNewContext(script, {...page});
        await button.click();
        assert.deepEqual(focused, [savedSummary, {
            ...savedSummary, description: 'scoreDisplay scoreFraction saveWarning', warningHidden: false,
        }]);
        assert.deepEqual(requests[2].answers, requests[0].answers);
        assert.notEqual(requests[2].attempt_id, requests[0].attempt_id);
    });
}

function incompleteQuiz(t) {
    t.mock.timers.enable({apis: ['setTimeout']});
    const focus = [], scroll = [], requests = [];
    const cards = [1, 2, 3, 4].map(id => {
        const reminder = {hidden: true};
        const inputs = [0, 1].map(value => ({
            value: String(value), checked: (id === 1 && value === 0) || (id === 3 && value === 1),
            focus() { focus.push([id, value]); },
            scrollIntoView() { scroll.push(id); },
        }));
        return {dataset: {questionId: String(id)}, inputs, reminder,
            appendChild(child) { child.parentElement = this; },
            querySelector(selector) {
            if (selector === '.answer-reminder') return reminder;
            if (selector === 'input:checked') return inputs.find(input => input.checked);
            if (selector === 'input[type="radio"]') return inputs[0];
            assert.fail(selector);
        }};
    });
    const nodes = {
        shuffleChoices: {addEventListener() {}},
        quizForm: {
            addEventListener(event, fn) { this[event] = fn; },
            querySelectorAll: selector => selector === '.question-card' ? cards : [],
        },
        gapNavigation: {hidden: true},
        nextUnanswered: {addEventListener(event, fn) { this[event] = fn; }},
        submitQuiz: {
            addEventListener(event, fn) { this[event] = fn; }, disabled: false,
            focus() { focus.push('submit'); },
            scrollIntoView() { scroll.push('submit'); },
        },
        submissionError: {hidden: true},
    };
    vm.runInNewContext(script.replace('totalQuestions = 2', 'totalQuestions = 4'), {
        crypto, AbortController, setTimeout, clearTimeout,
        document: {getElementById: id => nodes[id]},
        fetch(url, options) { requests.push(JSON.parse(options.body)); return new Promise(() => {}); },
    });
    const selected = () => cards.map(c => c.inputs.filter(i => i.checked).map(i => i.value));
    const change = card => nodes.quizForm.change({target: {closest: () => card}});
    return {nodes, cards, selected, change, focus, scroll, requests};
}

test('incomplete attempts focus the first gap without grading or changing answers', t => {
    const {nodes, cards, selected, change, focus, scroll, requests} = incompleteQuiz(t);
    const before = selected();
    assert.match(html, /<div id="gapNavigation" hidden[^>]*>\s*<button type="button"[^>]*id="nextUnanswered">Next unanswered question<\/button>/);
    change(cards[0]);
    assert.equal(nodes.gapNavigation.hidden, true);
    nodes.submitQuiz.click();
    assert.deepEqual(focus, [[2, 0]]);
    assert.deepEqual(scroll, [2]);
    assert.deepEqual(selected(), before);
    assert.equal(requests.length, 0);
    assert.equal(nodes.submitQuiz.disabled, false);
    assert.equal(cards[1].reminder.hidden, false);
    assert.match(cards[1].reminder.textContent, /^2 questions left/);
    assert.equal(nodes.gapNavigation.hidden, false);
    assert.equal(nodes.gapNavigation.parentElement, cards[1]);

    // Skip without selecting, then wrap back to the first gap.
    nodes.nextUnanswered.click();
    assert.equal(nodes.gapNavigation.parentElement, cards[3]);
    assert.equal(cards[3].reminder.hidden, false);
    nodes.nextUnanswered.click();
    assert.deepEqual(focus, [[2, 0], [4, 0], [2, 0]]);
    assert.deepEqual(scroll, [2, 4, 2]);
    assert.deepEqual(selected(), before);
    cards[1].inputs[1].checked = true;
    change(cards[1]);
    assert.equal(nodes.gapNavigation.parentElement, cards[1]);
    assert.equal(nodes.gapNavigation.hidden, false);
    assert.equal(cards[1].reminder.hidden, true);
    assert.equal(cards[3].reminder.hidden, false);
    assert.match(cards[3].reminder.textContent, /^1 question left/);
    nodes.nextUnanswered.click();
    assert.deepEqual(focus, [[2, 0], [4, 0], [2, 0], [4, 0]]);
    assert.deepEqual(scroll, [2, 4, 2, 4]);
    assert.deepEqual(selected(), [['0'], ['1'], ['1'], []]);
    assert.equal(requests.length, 0);
    cards[3].inputs[0].checked = true;
    change(cards[3]);
    assert.equal(nodes.gapNavigation.hidden, true);
    assert.ok(cards.every(card => card.reminder.hidden));
    nodes.submitQuiz.click();
    assert.deepEqual(requests.map(r => r.answers), [{'1': 0, '2': 1, '3': 1, '4': 0}]);
});

test('filling an earlier gap offers a separate jump to Submit without grading', t => {
    const {nodes, cards, selected, change, focus, scroll, requests} = incompleteQuiz(t);
    cards[3].inputs[0].checked = true;
    nodes.submitQuiz.click();
    assert.equal(nodes.nextUnanswered.textContent, 'Next unanswered question');
    cards[1].inputs[1].checked = true;
    change(cards[1]);
    assert.deepEqual(focus, [[2, 0]]);
    assert.deepEqual(scroll, [2]);
    assert.ok(cards.every(card => card.reminder.hidden));
    assert.equal(nodes.gapNavigation.hidden, false);
    assert.equal(nodes.gapNavigation.parentElement, cards[1]);
    assert.equal(nodes.nextUnanswered.textContent, 'Jump to Submit Quiz');
    assert.equal(requests.length, 0);

    nodes.nextUnanswered.click();
    assert.deepEqual(focus, [[2, 0], 'submit']);
    assert.deepEqual(scroll, [2, 'submit']);
    assert.equal(requests.length, 0);
    assert.deepEqual(selected(), [['0'], ['1'], ['1'], ['0']]);
    nodes.submitQuiz.click();
    assert.equal(nodes.gapNavigation.hidden, true);
    assert.deepEqual(requests.map(r => r.answers), [{'1': 0, '2': 1, '3': 1, '4': 0}]);
});

for (const reason of ['selection_changed', 'practice']) {
    test(reason + ' keeps feedback without retrying into another profile', async () => {
        const {button, nodes} = quizPage(() => Response.json({...grade, saved: false, save_reason: reason}));
        await button.click();
        assert.equal(nodes.scoreDisplay.textContent, '100%');
        assert.equal(nodes.saveWarning.hidden, false);
        assert.equal(nodes.retrySaveActions.hidden, true);
        assert.match(nodes.saveStatus.textContent, /My family/);
        assert.match(nodes.resultsBox['aria-describedby'], /saveStatus/);
    });
}

test('switch during save retry preserves the original selection and stops further saves', async () => {
    const {button, nodes, requests} = quizPage(count => Response.json({
        ...grade, saved: false, save_reason: count === 2 ? 'selection_changed' : undefined
    }));
    await button.click();
    await nodes.retrySave.click();
    assert.deepEqual(requests[1], requests[0]);
    assert.equal(nodes.retrySaveActions.hidden, true);
    assert.match(nodes.saveStatus.textContent, /sign-in changed/);
    assert.equal(nodes.scoreDisplay.textContent, '100%');
});
