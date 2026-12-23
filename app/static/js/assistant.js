const status = document.querySelector("#voice-status");

document.querySelectorAll("[data-copy]").forEach(button => {
  if (!navigator.clipboard) return;
  button.hidden = false;
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.parentElement.querySelector(".message").textContent);
      status.textContent = "Answer copied.";
    } catch {
      status.textContent = "Clipboard access was unavailable.";
    }
  });
});

document.querySelectorAll("[data-read]").forEach(button => {
  if (!window.speechSynthesis) return;
  button.hidden = false;
  button.addEventListener("click", () => {
    const text = button.parentElement.querySelector(".message").textContent;
    const speech = new SpeechSynthesisUtterance(text);
    speech.lang = /[\u0B80-\u0BFF]/.test(text) ? "ta-IN" : "en-US";
    speech.onend = () => { status.textContent = "Finished reading."; };
    speech.onerror = event => {
      if (event.error !== "interrupted" && event.error !== "canceled") {
        status.textContent = "Read-aloud is unavailable for this voice.";
      }
    };
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(speech);
  });
});

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Recognition) {
  const dictate = document.querySelector("#dictate");
  const language = document.querySelector("#voice-language");
  const question = document.querySelector("textarea");
  let activeRecognition = null;
  dictate.hidden = false;
  language.hidden = false;
  function finish(message) {
    activeRecognition = null;
    dictate.textContent = "Dictate";
    if (message) status.textContent = message;
  }

  dictate.addEventListener("click", () => {
    if (activeRecognition) {
      const recognition = activeRecognition;
      finish("Dictation canceled.");
      recognition.abort();
      return;
    }
    const recognition = new Recognition();
    recognition.lang = language.querySelector("select").value;
    recognition.onstart = () => {
      if (activeRecognition === recognition) status.textContent = "Listening…";
    };
    recognition.onspeechend = () => {
      if (activeRecognition === recognition) status.textContent = "Processing speech…";
    };
    recognition.onerror = event => {
      if (activeRecognition === recognition) {
        finish(event.error === "not-allowed" ? "Microphone permission is required." : "Voice input was unavailable.");
      }
    };
    recognition.onresult = event => {
      if (activeRecognition !== recognition) return;
      question.value = event.results[0][0].transcript.slice(0, 2000);
      finish("Dictation added to your question.");
    };
    recognition.onend = () => {
      if (activeRecognition === recognition) finish("Dictation ended without a transcript.");
    };
    try {
      activeRecognition = recognition;
      dictate.textContent = "Cancel dictation";
      status.textContent = "Waiting for the microphone…";
      recognition.start();
    } catch {
      finish("Voice input was unavailable.");
    }
  });
}

document.querySelector("#clear-chat")?.addEventListener("submit", event => {
  if (!window.confirm("Clear this conversation?")) event.preventDefault();
});
