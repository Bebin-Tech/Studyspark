const form = document.querySelector("#quiz-form");
const questions = Array.from(form.querySelectorAll("fieldset"));
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
const position = document.querySelector("#position");
const timer = document.querySelector("#timer");
const started = Date.now();
let index = 0;

function showQuestion() {
  questions.forEach((question, number) => { question.hidden = index !== number; });
  previous.disabled = index === 0;
  next.disabled = index === questions.length - 1;
  position.textContent = `Question ${index + 1} of ${questions.length}`;
}

function showTime() {
  const seconds = Math.floor((Date.now() - started) / 1000);
  timer.textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

document.querySelector("#quiz-nav").hidden = false;
previous.addEventListener("click", () => { index -= 1; showQuestion(); });
next.addEventListener("click", () => { index += 1; showQuestion(); });
form.addEventListener("submit", event => {
  if (!window.confirm("Submit your answers?")) event.preventDefault();
});
showQuestion();
showTime();
setInterval(showTime, 1000);
