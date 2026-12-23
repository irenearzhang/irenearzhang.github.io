// Set the colour before first paint. The visitor's choice lasts for this tab.
(() => {
  const root = document.documentElement;
  let chosen, timer;

  function readChoice() {
    try {
      const saved = sessionStorage.getItem('light');
      chosen = saved === 'morning' || saved === 'evening' ? saved : null;
    } catch { /* Storage can be blocked. Keep the in-memory choice. */ }
  }

  function byClock(now) {
    return now.getHours() >= 7 && now.getHours() < 18 ? 'morning' : 'evening';
  }

  readChoice();
  root.dataset.light = chosen || byClock(new Date());

  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('light');
    const word = document.getElementById('word');

    function refresh() {
      clearTimeout(timer);
      const now = new Date();
      const light = chosen || byClock(now);
      root.dataset.light = light;
      button.textContent = light === 'morning' ? 'Nighttime mode' : 'Daytime mode';

      // Wake at the next actual change, not once per minute in every open tab.
      let next = Infinity;
      if (!chosen) {
        const boundary = new Date(now);
        const hour = now.getHours();
        boundary.setHours(hour < 7 ? 7 : hour < 18 ? 18 : 24 + 7, 0, 0, 0);
        next = boundary.getTime();
      }
      if (word) {
        // Local calendar days, including the short and long days around DST.
        const day = new Date(word.dataset.date + 'T00:00:00');
        const week = new Date(day);
        day.setDate(day.getDate() + 2);
        week.setDate(week.getDate() + 7);
        if (now < day) {
          word.textContent = 'Today, Irene learned the word';
          next = Math.min(next, day.getTime());
        } else if (now < week) {
          word.textContent = 'This week, Irene learned the word';
          next = Math.min(next, week.getTime());
        } else {
          word.textContent = 'Recently, Irene learned the word';
        }
      }
      if (Number.isFinite(next) && !document.hidden) {
        timer = setTimeout(refresh, Math.min(next - now.getTime(), 2147483647));
      }
    }

    button.addEventListener('click', () => {
      chosen = root.dataset.light === 'morning' ? 'evening' : 'morning';
      try { sessionStorage.setItem('light', chosen); } catch { /* Optional. */ }
      refresh();
    });
    document.addEventListener('visibilitychange', refresh);
    window.addEventListener('pageshow', event => {
      if (event.persisted) {
        readChoice();
        refresh();
      }
    });
    refresh();
    button.hidden = false;
  });
})();
