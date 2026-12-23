---
name: Firefox keyboard checks
description: Timing of native button focus indicators in Firefox
---
Wait for computed focus styling rather than inspecting it immediately after Tab.
**Why:** Firefox can report `:focus-visible` with a zero-width native outline during a button transition.
**How to apply:** Poll for a nonzero visible outline with a bounded timeout; don't use fixed sleeps.
