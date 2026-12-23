const controls = document.querySelector("#notes-audio");
if (controls && window.speechSynthesis && window.SpeechSynthesisUtterance) {
  const status = controls.querySelector("[role=status]");
  const toggle = controls.querySelector("button");
  const language = controls.querySelector("select");
  let playback = null;
  controls.hidden = false;

  function finish(message) {
    playback = null;
    toggle.textContent = "Listen to notes";
    status.textContent = message;
  }

  toggle.addEventListener("click", () => {
    if (playback) {
      finish("Reading stopped.");
      window.speechSynthesis.cancel();
      return;
    }
    const source = document.querySelector("#extracted-notes").textContent.trim();
    const parts = source.match(/\S[\s\S]{0,179}(?=\s|$)|\S{1,180}/gu) || [];
    const run = {index: 0, language: language.value, utterance: null};
    playback = run;
    toggle.textContent = "Stop reading";
    status.textContent = "Reading notes…";

    function speakNext() {
      if (playback !== run) return;
      if (run.index === parts.length) {
        finish("Finished reading.");
        return;
      }
      run.utterance = new SpeechSynthesisUtterance(parts[run.index++]);
      run.utterance.lang = run.language;
      run.utterance.onend = speakNext;
      run.utterance.onerror = () => {
        if (playback === run) finish("Read-aloud is unavailable for this voice.");
      };
      window.speechSynthesis.speak(run.utterance);
    }
    speakNext();
  });

  window.addEventListener("pagehide", () => {
    if (playback) {
      finish("Reading stopped.");
      window.speechSynthesis.cancel();
    }
  });
}
