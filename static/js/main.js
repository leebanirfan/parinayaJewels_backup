/*
  static/js/main.js - Interactive Search & Filtering Helpers

  Beginner note:
  1. Live Search Suggestions:
     As the visitor types into the header search box (#search-box), this script
     waits 200ms (debouncing) and asks Flask's /api/search endpoint for matching
     jewellery items, then renders a clickable dropdown below the search bar.
  2. Auto-Submit Filters:
     Dropdowns marked with data-auto-submit="true" submit their parent form as
     soon as the visitor picks a category or sort order.
*/

(function () {
  const searchBox = document.getElementById("search-box");
  const suggestionList = document.getElementById("suggestions");
  const categoryContext = document.getElementById("search-category-context");

  let debounceTimer = null;
  let activeIndex = -1;
  let currentItems = [];

  function hideSuggestions() {
    if (!suggestionList || !searchBox) return;
    suggestionList.hidden = true;
    suggestionList.innerHTML = "";
    searchBox.setAttribute("aria-expanded", "false");
    activeIndex = -1;
    currentItems = [];
  }

  function highlightOption(index) {
    if (!suggestionList) return;
    const options = suggestionList.querySelectorAll("li.suggestion-item");
    options.forEach(function (el, i) {
      el.classList.toggle("is-active", i === index);
    });
  }

  function chooseSuggestion(item) {
    if (!searchBox || !item) return;
    searchBox.value = item.name;
    hideSuggestions();
    if (searchBox.form) {
      searchBox.form.submit();
    }
  }

  function renderSuggestions(items) {
    if (!suggestionList || !searchBox) return;
    suggestionList.innerHTML = "";
    currentItems = items;
    activeIndex = -1;

    if (!items || items.length === 0) {
      const emptyLi = document.createElement("li");
      emptyLi.className = "suggestion-empty";
      emptyLi.textContent = "No matching jewellery found.";
      suggestionList.appendChild(emptyLi);
      suggestionList.hidden = false;
      searchBox.setAttribute("aria-expanded", "true");
      return;
    }

    items.forEach(function (item, idx) {
      const li = document.createElement("li");
      li.className = "suggestion-item";
      li.setAttribute("role", "option");

      const thumb = document.createElement("img");
      thumb.className = "suggestion-thumb";
      thumb.src = item.image_url;
      thumb.alt = "";

      const meta = document.createElement("div");
      meta.className = "suggestion-meta";

      const title = document.createElement("span");
      title.className = "suggestion-name";
      title.textContent = item.name;

      const sub = document.createElement("span");
      sub.className = "suggestion-cat";
      sub.textContent = item.category;

      meta.appendChild(title);
      meta.appendChild(sub);

      const price = document.createElement("span");
      price.className = "suggestion-price";
      price.textContent = item.formatted_price;

      li.appendChild(thumb);
      li.appendChild(meta);
      li.appendChild(price);

      li.addEventListener("mouseenter", function () {
        activeIndex = idx;
        highlightOption(activeIndex);
      });

      li.addEventListener("mousedown", function (event) {
        // Use mousedown so click completes before input blur hides the list.
        event.preventDefault();
        chooseSuggestion(item);
      });

      suggestionList.appendChild(li);
    });

    suggestionList.hidden = false;
    searchBox.setAttribute("aria-expanded", "true");
  }

  if (searchBox && suggestionList) {
    searchBox.addEventListener("input", function () {
      const q = searchBox.value.trim();
      clearTimeout(debounceTimer);

      if (q.length < 2) {
        hideSuggestions();
        return;
      }

      debounceTimer = setTimeout(function () {
        const params = new URLSearchParams({ q: q });
        if (categoryContext && categoryContext.value) {
          params.set("category", categoryContext.value);
        }

        fetch("/api/search?" + params.toString())
          .then(function (res) {
            if (!res.ok) throw new Error("Search request failed");
            return res.json();
          })
          .then(renderSuggestions)
          .catch(hideSuggestions);
      }, 200);
    });

    searchBox.addEventListener("keydown", function (event) {
      if (suggestionList.hidden || currentItems.length === 0) return;

      if (event.key === "ArrowDown") {
        event.preventDefault();
        activeIndex = (activeIndex + 1) % currentItems.length;
        highlightOption(activeIndex);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        activeIndex = (activeIndex - 1 + currentItems.length) % currentItems.length;
        highlightOption(activeIndex);
      } else if (event.key === "Enter" && activeIndex >= 0) {
        event.preventDefault();
        chooseSuggestion(currentItems[activeIndex]);
      } else if (event.key === "Escape") {
        hideSuggestions();
      }
    });

    document.addEventListener("click", function (event) {
      if (!searchBox.form || !searchBox.form.contains(event.target)) {
        hideSuggestions();
      }
    });
  }

  // Auto-submit dropdowns (category & sort) for snappy filtering.
  const autoSelects = document.querySelectorAll('select[data-auto-submit="true"]');
  autoSelects.forEach(function (selectEl) {
    selectEl.addEventListener("change", function () {
      if (selectEl.form) {
        selectEl.form.submit();
      }
    });
  });

  // Confirm before deleting a jewellery item from the Admin Dashboard.
  const deleteForms = document.querySelectorAll("form.delete-confirm-form");
  deleteForms.forEach(function (formEl) {
    formEl.addEventListener("submit", function (event) {
      const itemName = formEl.dataset.itemName || "this item";
      if (!window.confirm('Delete "' + itemName + '"? This cannot be undone.')) {
        event.preventDefault();
      }
    });
  });

  // Quick-pick built-in SVG image chips on the Admin Add/Edit form.
  const imageInput = document.getElementById("image");
  const presetButtons = document.querySelectorAll("[data-image-preset]");
  if (imageInput && presetButtons.length > 0) {
    presetButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        imageInput.value = btn.getAttribute("data-image-preset") || "";
        imageInput.focus();
      });
    });
  }
})();
