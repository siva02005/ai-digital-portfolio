const form = document.getElementById("analyze-form");
const usernameInput = document.getElementById("username");
const submitBtn = document.getElementById("submit-btn");
const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");

const overviewList = document.getElementById("overview-list");
const strengthsList = document.getElementById("strengths-list");
const nextStepEl = document.getElementById("next-step");
const repoGrid = document.getElementById("repo-grid");

function setStatus(message, isError = false) {
  statusEl.textContent = message;
  statusEl.style.color = isError ? "#8f1f1f" : "#5a4722";
}

function resetResults() {
  overviewList.innerHTML = "";
  strengthsList.innerHTML = "";
  nextStepEl.textContent = "";
  repoGrid.innerHTML = "";
}

function renderList(listEl, items = []) {
  listEl.innerHTML = "";
  items.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    listEl.appendChild(li);
  });
}

function renderRepos(repos = []) {
  repoGrid.innerHTML = "";

  repos.forEach((repo) => {
    const card = document.createElement("article");
    card.className = "repo-item";

    const title = document.createElement("h3");
    title.textContent = repo.name || "Untitled";

    const desc = document.createElement("p");
    desc.textContent = repo.description || "No description available.";

    const meta = document.createElement("p");
    meta.className = "repo-meta";
    meta.textContent = `Language: ${repo.language || "Unknown"} | Stars: ${repo.stars || 0}`;

    const link = document.createElement("a");
    link.href = repo.html_url || "#";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "View Repository";

    card.appendChild(title);
    card.appendChild(desc);
    card.appendChild(meta);
    card.appendChild(link);
    repoGrid.appendChild(card);
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const username = usernameInput.value.trim();
  if (!username) {
    setStatus("Please enter a GitHub username.", true);
    return;
  }

  submitBtn.disabled = true;
  setStatus("Analyzing portfolio with GitHub + Gemini...");
  resetResults();
  resultsEl.classList.add("hidden");

  try {
    const response = await fetch("/analyze", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ username }),
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Analysis failed.");
    }

    const analysis = data.analysis || {};

    renderList(overviewList, analysis.professional_overview || []);
    renderList(strengthsList, analysis.core_strengths || []);
    nextStepEl.textContent = analysis.next_step_skill || "No recommendation generated.";
    renderRepos(data.repositories || []);

    resultsEl.classList.remove("hidden");
    setStatus(`Analysis ready for @${data.username}.`);
  } catch (error) {
    setStatus(error.message || "Something went wrong.", true);
  } finally {
    submitBtn.disabled = false;
  }
});
