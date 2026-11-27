const speedInput = 'input[aria-label="Speed (km/h)"]';
const speedometer = "[data-speedometer]";
const watchedControls = `${speedInput}, ${speedometer}`;
const numberFormat = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
let previousScene;

const cueSelector = "[data-traffic-sound][data-traffic-event]";
const appControls = ".st-key-console, [data-testid='stDialog']";
const majorButtons = new Set(["Power on", "Start →", "Continue", "Run simulation →", "Use these two routes"]);
let audioInstalled = false;

function installAudio() {
  if (audioInstalled) return;
  audioInstalled = true;

  const players = new Map();
  const seenEvents = new Set();
  let unlocked = navigator.userActivation?.hasBeenActive ?? false;
  let narration;
  let pendingWelcome;
  let musicMuted = false;
  try {
    musicMuted = localStorage.getItem("traffic-music-muted") === "true";
  } catch {
    // Keep the setting for this page if storage is disabled.
  }

  function syncMusicToggle() {
    const button = document.querySelector("[data-music-toggle]");
    if (!button) return;
    button.setAttribute("aria-pressed", String(musicMuted));
    const label = musicMuted ? "Music off" : "Music on";
    if (button.textContent !== label) button.textContent = label;
  }

  function startMusic() {
    if (musicMuted) return;
    const music = playerFor("bgmusic");
    if (music?.paused) {
      music.loop = true;
      music.volume = narration ? 0.07 : 0.18;
      play(music);
    }
  }

  function playerFor(sound) {
    if (players.has(sound)) return players.get(sound);
    const source = document.querySelector(`.st-key-sound_${sound} audio`);
    const url = source?.currentSrc || source?.src || source?.querySelector("source")?.src;
    if (!url) return undefined;
    const player = new Audio(url);
    player.preload = "auto";
    players.set(sound, player);
    return player;
  }

  function play(player) {
    if (player) player.play().catch(() => {});
  }

  function playEffect(sound) {
    for (const name of ["button1", "button2", "error"]) {
      const effect = players.get(name);
      if (effect) effect.pause();
    }
    const effect = playerFor(sound);
    if (effect) effect.currentTime = 0;
    play(effect);
  }

  function stopNarration() {
    if (!narration) return;
    const { player } = narration;
    narration = undefined;
    player.onended = null;
    player.pause();
    const music = players.get("bgmusic");
    if (music) music.volume = 0.18;
  }

  function finishNarration() {
    stopNarration();
    const welcome = pendingWelcome && document.querySelector(
      `${cueSelector}[data-traffic-event="${pendingWelcome}"]`
    );
    pendingWelcome = undefined;
    if (welcome) speak(welcome);
  }

  function speak(cue) {
    const sound = cue.dataset.trafficSound;
    const player = playerFor(sound);
    if (!player) return;
    stopNarration();
    pendingWelcome = undefined;
    narration = { cue, player };
    const music = players.get("bgmusic");
    if (music) music.volume = 0.07;
    player.currentTime = 0;
    player.onended = finishNarration;
    player.play().catch(() => {
      if (narration?.cue === cue) finishNarration();
    });
  }

  function syncCues() {
    syncMusicToggle();
    if (!unlocked) return;
    if (!musicMuted && !players.has("bgmusic")) startMusic();
    const cues = [...document.querySelectorAll(cueSelector)];
    if (narration && narration.cue.dataset.trafficSound !== "monkesound" &&
        !cues.some((cue) => cue.dataset.trafficEvent === narration.cue.dataset.trafficEvent)) {
      stopNarration();
    }

    for (const cue of cues) {
      const { trafficSound: sound, trafficEvent: event } = cue.dataset;
      if (seenEvents.has(event) || !playerFor(sound)) continue;
      seenEvents.add(event);
      if (sound === "error") {
        playEffect(sound);
      } else if (sound === "mainstartpage" &&
                 narration?.cue.dataset.trafficSound === "monkesound") {
        pendingWelcome = event;
      } else {
        speak(cue);
      }
    }
  }

  document.addEventListener("click", (event) => {
    if (event.target.closest("[data-music-toggle]")) {
      unlocked = true;
      musicMuted = !musicMuted;
      try {
        localStorage.setItem("traffic-music-muted", String(musicMuted));
      } catch {
        // The toggle still works for this page.
      }
      if (musicMuted) players.get("bgmusic")?.pause();
      else startMusic();
      syncMusicToggle();
      return;
    }

    const button = event.target.closest(
      '[data-testid="stButton"] button, button[data-testid="stPopoverButton"]'
    );
    if (!button || button.disabled || !button.closest(appControls)) return;

    unlocked = true;
    startMusic();
    const label = button.textContent.trim();
    playEffect(majorButtons.has(label) ? "button2" : "button1");
  }, true);

  document.addEventListener("focusout", (event) => {
    const input = event.target;
    if (unlocked && input instanceof HTMLInputElement && input.closest(appControls) &&
        input.closest('[data-testid="stNumberInput"]') &&
        (input.validity.badInput || input.validity.rangeUnderflow || input.validity.rangeOverflow)) {
      playEffect("error");
    }
  }, true);

  // The car renders before the Python run finishes, and map dialogs can rerun on their own.
  syncMusicToggle();
  const observer = new MutationObserver(syncCues);
  observer.observe(document.body, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["data-traffic-event", "src"],
  });
  syncCues();
}

let guideInstalled = false;

function installGuide() {
  if (guideInstalled) return;
  guideInstalled = true;

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-guide-open], [data-guide-close]");
    if (!trigger) return;
    const dialog = document.getElementById("traffic-guide");
    if (trigger.hasAttribute("data-guide-open") && !dialog.open) dialog.showModal();
    else if (trigger.hasAttribute("data-guide-close")) dialog.close();
  });
}

function updateSpeedometers(screen) {
  for (const gauge of screen.querySelectorAll(speedometer)) {
    const input = screen.querySelector(`.st-key-${gauge.dataset.speedometer} ${speedInput}`);
    if (!input) continue;

    const value = Number(input.value);
    const valid = input.value.trim() !== "" && Number.isFinite(value) && value >= 1;
    const reading = valid ? numberFormat.format(value) : "–";
    const angle = valid ? Math.min(value, 120) * 1.5 : 0;
    const digits = gauge.querySelector("strong");
    if (digits.textContent !== reading) digits.textContent = reading;
    gauge.querySelector(".speedometer-dial").style.setProperty("--speed-angle", `${angle}deg`);
  }
}

function playIntro(selector, finish) {
  if (reducedMotion.matches) {
    finish();
    return;
  }

  let active = true;
  let crossing;
  const observer = new MutationObserver(prepare);

  function prepare() {
    const portrait = document.querySelector(`${selector} .intro-portrait`);
    if (!portrait) return;
    observer.disconnect();

    portrait.decode().then(() => {
      if (!active) return;
      crossing = portrait.animate(
        [
          { left: "0%", transform: "translateX(-100%)" },
          { left: "100%", transform: "translateX(0)" },
        ],
        { duration: 1600, easing: "linear", fill: "both" }
      );
      crossing.finished.then(() => {
        if (active) finish();
      }, () => {});
    }, () => {
      if (active) finish();
    });
  }

  observer.observe(document.body, { subtree: true, childList: true });
  prepare();
  return () => {
    active = false;
    observer.disconnect();
    crossing?.cancel();
  };
}

export default function ({ data, setTriggerValue }) {
  installAudio();
  installGuide();
  const { scene, direction } = data;
  const selector = `.st-key-console .st-key-screen_${scene}_${direction}`;
  const isNavigation = previousScene !== undefined && previousScene !== scene;
  const fromIntro = previousScene === "boot";
  previousScene = scene;

  if (scene === "boot") {
    return playIntro(selector, () => setTriggerValue("intro_finished", true));
  }

  function onSpeedInput(event) {
    if (event.target.matches(speedInput)) {
      const screen = event.target.closest(selector);
      if (screen) updateSpeedometers(screen);
    }
  }

  let sweep;
  let observer;
  let cleanupTimer;
  const frame = requestAnimationFrame(() => {
    const screen = document.querySelector(selector);
    if (!screen) return;

    if (scene === "trips") {
      updateSpeedometers(screen);
      observer = new MutationObserver((records) => {
        const changed = records.some((record) =>
          record.type === "attributes"
            ? record.target.matches(speedInput)
            : [...record.addedNodes].some((node) =>
                node instanceof Element &&
                (node.matches(watchedControls) || node.querySelector(watchedControls))
              )
        );
        if (changed) updateSpeedometers(screen);
      });
      observer.observe(screen, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeFilter: ["value"],
      });
      document.addEventListener("input", onSpeedInput);
    }

    if (!isNavigation) return;
    screen.scrollTop = 0;
    if (fromIntro || scene === "running" || reducedMotion.matches) return;

    sweep = document.createElement("div");
    sweep.className = "crt-sweep";
    sweep.setAttribute("aria-hidden", "true");
    sweep.addEventListener("animationend", () => sweep.remove(), { once: true });
    screen.append(sweep);
    cleanupTimer = setTimeout(() => sweep.remove(), 650);
  });

  return () => {
    cancelAnimationFrame(frame);
    clearTimeout(cleanupTimer);
    observer?.disconnect();
    document.removeEventListener("input", onSpeedInput);
    sweep?.remove();
  };
}