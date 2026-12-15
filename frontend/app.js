(() => {
  "use strict";

  const API_BASE = window.location.port === "8000" || window.location.protocol === "file:"
    ? "http://127.0.0.1:5000/api"
    : `${window.location.origin}/api`;
  const USER_KEY = "facilitybook.user";
  const user = () => {
    try { return JSON.parse(localStorage.getItem(USER_KEY) || "null"); }
    catch { localStorage.removeItem(USER_KEY); return null; }
  };
  const accessToken = () => user()?.token || user()?.access_token;
  const toastRegion = document.querySelector("#toast-region");

  function toast(message, error = false) {
    if (!message || !toastRegion) return;
    const item = document.createElement("div");
    item.className = `toast${error ? " error" : ""}`;
    item.setAttribute("role", error ? "alert" : "status");
    const label = document.createElement("strong");
    label.textContent = error ? "Unable to complete" : "FacilityBook";
    const text = document.createElement("p");
    text.textContent = message;
    item.append(label, text);
    toastRegion.append(item);
    window.setTimeout(() => item.remove(), 4800);
  }

  const savedSession = user();
  if (savedSession && !(savedSession.token || savedSession.access_token)) {
    localStorage.removeItem(USER_KEY);
  }

  async function api(path, options = {}, notify = false) {
    try {
      const response = await fetch(`${API_BASE}${path}`, {
        ...options,
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          ...(accessToken()
            ? { Authorization: `Bearer ${accessToken()}` }
            : {}),
          ...(options.headers || {}),
        },
      });
      const result = await response.json();
      if (!response.ok || result.status !== "success") {
        if (response.status === 401) {
          localStorage.removeItem(USER_KEY);
          renderNavbar();
          if (["admin.html", "facilities.html"].includes(location.pathname.split("/").pop())) {
            location.replace("login.html");
          }
        }
        const message = result.notification || result.message || "The request failed.";
        if (notify) toast(message, true);
        const error = new Error(message);
        error.payload = result;
        throw error;
      }
      if (notify) toast(result.notification || result.message || "Done.");
      return result.data;
    } catch (error) {
      if (error instanceof TypeError) {
        const message = "Could not reach the backend. Start Flask at 127.0.0.1:5000 and try again.";
        if (notify) toast(message, true);
        error.message = message;
      }
      throw error;
    }
  }

  function escapeHtml(value = "") {
    return String(value).replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);
  }

  function localDate() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  }

  function formatCurrency(cents) {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      minimumFractionDigits: 2,
    }).format(cents / 100);
  }

  function renderNavbar() {
    const nav = document.querySelector("#site-nav");
    if (!nav) return;
    const currentPage = location.pathname.split("/").pop() || "index.html";
    const currentUser = user();
    const links = [["index.html", "Home"], ["facilities.html", "Facilities"]];
    if (currentUser?.role === "ADMIN") links.push(["admin.html", "Dashboard"]);
    links.push(["contact.html", "Contact"]);
    nav.innerHTML = `
      <div class="nav-wrap">
        <a class="brand" href="index.html"><span class="brand-mark">F</span><span>FacilityBook</span></a>
        <button class="nav-toggle" type="button" aria-label="Toggle navigation" aria-expanded="false">☰</button>
        <nav class="nav-links" aria-label="Main navigation">
          ${links.map(([href, title]) => `<a href="${href}" ${href === currentPage ? 'aria-current="page"' : ""}>${title}</a>`).join("")}
          ${currentUser ? "" : '<a href="login.html">Sign in</a>'}
          ${currentUser ? "" : '<a href="register.html">Create account</a>'}
        </nav>
        <div class="nav-user">${currentUser ? `<span>Welcome, ${escapeHtml(currentUser.name)}</span><button class="button button-ghost" id="logout-button" type="button">Log out</button>` : ""}</div>
      </div>`;
    nav.querySelector(".nav-toggle").addEventListener("click", (event) => {
      const menu = nav.querySelector(".nav-links");
      const opened = menu.classList.toggle("open");
      event.currentTarget.setAttribute("aria-expanded", String(opened));
    });
    nav.querySelector("#logout-button")?.addEventListener("click", async () => {
      const signedInUser = user();
      try {
        await api("/auth/logout", {
          method: "POST",
          body: JSON.stringify({ user_id: signedInUser.user_id }),
        }, true);
        localStorage.removeItem(USER_KEY);
        renderNavbar();
      } catch { /* The error is shown by the shared API handler. */ }
    });
  }

  async function loadFacilities() {
    const target = document.querySelector("#facility-list");
    if (!target) return;
    try {
      const facilities = await api("/facilities");
      const icons = ["♜", "♟", "✦", "⌘", "▤", "◇"];
      target.innerHTML = facilities.map((facility, index) => `
        <article class="card facility-card">
          <div class="facility-icon" aria-hidden="true">${icons[index % icons.length]}</div>
          <h3>${escapeHtml(facility.name)}</h3>
          <p>${escapeHtml(facility.description)}</p>
          <p class="facility-price">${formatCurrency(facility.price_cents)} <span>per booking</span></p>
          <a class="card-link" href="facilities.html?facility=${facility.id}">Explore &amp; book →</a>
        </article>`).join("");
    } catch (error) {
      target.innerHTML = `<p class="empty-state">${escapeHtml(error.message)}</p>`;
    }
  }

  let refreshAvailability = null;
  let latestReceipt = null;

  async function initFacilitiesPage() {
    const selector = document.querySelector("#facility-select");
    const dateInput = document.querySelector("#booking-date");
    if (!selector || !dateInput) return;
    const dialog = document.querySelector("#booking-confirm-dialog");
    const confirmButton = document.querySelector("#confirm-booking");
    const checkoutSection = document.querySelector("#checkout-section");
    let pendingBooking = null;
    dateInput.value = localDate();
    dateInput.min = localDate();
    try {
      const facilities = await api("/facilities");
      selector.innerHTML = facilities.map((item) =>
        `<option value="${item.id}" data-price-cents="${item.price_cents}">${escapeHtml(item.name)}</option>`).join("");
      const requested = new URLSearchParams(location.search).get("facility");
      if (requested && facilities.some((facility) => String(facility.id) === requested)) {
        selector.value = requested;
      }
      await Promise.all([loadAvailability(), loadBookings()]);
    } catch (error) {
      document.querySelector("#slots").innerHTML = `<p class="empty-state">${escapeHtml(error.message)}</p>`;
    }
    selector.addEventListener("change", loadAvailability);
    dateInput.addEventListener("change", loadAvailability);
    document.querySelector("#refresh-bookings").addEventListener("click", loadBookings);
    refreshAvailability = loadAvailability;
    document.querySelector("#cancel-booking-confirmation").addEventListener("click", () => {
      pendingBooking = null;
      dialog.close();
    });
    dialog.addEventListener("cancel", () => {
      pendingBooking = null;
    });
    confirmButton.addEventListener("click", confirmBooking);
    document.querySelectorAll("[data-payment-method]").forEach((button) => {
      button.addEventListener("click", () => {
        if (!latestReceipt) return;
        latestReceipt.payment_method = button.dataset.paymentMethod;
        latestReceipt.payment_status = button.dataset.paymentMethod === "Pay at venue"
          ? "Due at venue (demo)"
          : "Demo selection only — not processed";
        document.querySelectorAll("[data-payment-method]").forEach((option) => {
          option.setAttribute("aria-pressed", String(option === button));
        });
        renderReceipt(latestReceipt);
        const message = button.dataset.paymentMethod === "Pay at venue"
          ? "Pay at venue selected. No payment has been taken."
          : "Demo option selected. No real payment was processed.";
        toast(message);
      });
    });
    document.querySelector("#download-receipt").addEventListener("click", downloadReceipt);

    async function loadAvailability() {
      if (!selector.value || !dateInput.value) return;
      const target = document.querySelector("#slots");
      target.innerHTML = '<p class="loading">Checking availability…</p>';
      try {
        const result = await api(`/facilities/${selector.value}/availability?date=${encodeURIComponent(dateInput.value)}`);
        selector.options[selector.selectedIndex].dataset.priceCents =
          result.facility.price_cents;
        document.querySelector("#facility-price").textContent =
          `${formatCurrency(result.facility.price_cents)} per booking`;
        target.innerHTML = result.slots.map((slot) => `
          <div class="slot">
            <span class="slot-time">${escapeHtml(slot.time_slot)}</span>
            ${slot.available
              ? `<span class="badge badge-available">Available</span><button class="button button-ghost" type="button" data-slot="${escapeHtml(slot.time_slot)}">Book</button>`
              : '<span class="badge badge-booked">Booked</span>'}
          </div>`).join("");
        target.querySelectorAll("[data-slot]").forEach((button) => {
          button.addEventListener("click", () => reviewBooking(button.dataset.slot));
        });
      } catch (error) {
        target.innerHTML = `<p class="empty-state">${escapeHtml(error.message)}</p>`;
      }
    }

    function reviewBooking(timeSlot) {
      const currentUser = user();
      if (!currentUser || !accessToken()) {
        toast("Please sign in before booking a facility.", true);
        location.replace("login.html");
        return;
      }
      pendingBooking = {
        user_id: currentUser.user_id,
        facility_id: Number(selector.value),
        date: dateInput.value,
        time_slot: timeSlot,
      };
      document.querySelector("#confirm-facility").textContent =
        selector.options[selector.selectedIndex].textContent;
      document.querySelector("#confirm-date").textContent =
        new Date(`${dateInput.value}T12:00:00`).toLocaleDateString(undefined, {
          year: "numeric", month: "long", day: "numeric",
        });
      document.querySelector("#confirm-time").textContent = timeSlot;
      dialog.showModal();
    }

    async function confirmBooking() {
      if (!pendingBooking) return;
      const token = accessToken();
      if (!token) {
        localStorage.removeItem(USER_KEY);
        renderNavbar();
        location.replace("login.html");
        return;
      }
      confirmButton.disabled = true;
      try {
        const bookingResult = await api("/bookings", {
          method: "POST",
          credentials: "include",
          headers: { Authorization: `Bearer ${token}` },
          body: JSON.stringify(pendingBooking),
        }, true);
        const bookingUser = user();
        latestReceipt = {
          ...pendingBooking,
          booking_id: bookingResult.booking_id,
          facility_name: bookingResult.facility_name
            || selector.options[selector.selectedIndex].textContent,
          member_name: bookingUser?.name || "FacilityBook member",
          member_email: bookingUser?.email || "",
          amountCents: bookingResult.price_cents,
          payment_method: "Not selected",
          payment_status: "Awaiting payment choice",
        };
        document.querySelector("#booking-amount").textContent =
          formatCurrency(latestReceipt.amountCents);
        document.querySelector("#checkout-heading").textContent = "Your booking is reserved";
        document.querySelectorAll("[data-payment-method]").forEach((button) => {
          button.disabled = false;
          button.setAttribute("aria-pressed", "false");
        });
        renderReceipt(latestReceipt);
        checkoutSection.hidden = false;
        pendingBooking = null;
        dialog.close();
        checkoutSection.scrollIntoView({ behavior: "smooth", block: "start" });
        await Promise.all([loadAvailability(), loadBookings()]);
      } catch { /* The error is shown by the shared API handler. */ }
      finally { confirmButton.disabled = false; }
    }
  }

  async function loadBookings() {
    const target = document.querySelector("#my-bookings");
    if (!target) return;
    const currentUser = user();
    if (!currentUser) {
      target.innerHTML = '<p class="empty-state">Sign in to see and manage your bookings. <a class="card-link" href="login.html">Sign in →</a></p>';
      return;
    }
    try {
      const bookings = await api(`/bookings?user_id=${encodeURIComponent(currentUser.user_id)}`);
      if (!bookings.length) {
        target.innerHTML = '<p class="empty-state">No bookings yet. Choose a facility and reserve a slot.</p>';
        return;
      }
      target.innerHTML = bookings.map((booking) => `
        <div class="booking-row">
          <div><strong>${escapeHtml(booking.facility_name)}</strong><div class="booking-meta">${escapeHtml(booking.booking_date)} · ${escapeHtml(booking.time_slot)}</div></div>
          <span class="badge ${booking.status === "CONFIRMED" ? "badge-available" : "badge-neutral"}">${escapeHtml(booking.status)}</span>
          <span class="booking-meta">Booking #${booking.id}</span>
          ${booking.status === "CONFIRMED" ? `<button class="button button-danger" data-cancel="${booking.id}" type="button">Cancel</button>` : ""}
        </div>`).join("");
      target.querySelectorAll("[data-cancel]").forEach((button) => {
        button.addEventListener("click", async () => {
          button.disabled = true;
          try {
            const bookingId = Number(button.dataset.cancel);
            await api(`/bookings/${bookingId}/cancel`, { method: "PATCH" }, true);
            if (latestReceipt?.booking_id === bookingId) {
              latestReceipt.cancelled = true;
              latestReceipt.payment_status = "Booking cancelled";
              document.querySelector("#checkout-heading").textContent = "This booking was cancelled";
              document.querySelectorAll("[data-payment-method]").forEach((option) => {
                option.disabled = true;
              });
              renderReceipt(latestReceipt);
            }
            await Promise.all([loadBookings(), refreshSlotsIfVisible()]);
          } catch { button.disabled = false; }
        });
      });
    } catch (error) {
      target.innerHTML = `<p class="empty-state">${escapeHtml(error.message)}</p>`;
    }
  }

  async function refreshSlotsIfVisible() {
    if (refreshAvailability) await refreshAvailability();
  }

  function renderReceipt(receipt) {
    const dateLabel = new Date(`${receipt.date}T12:00:00`).toLocaleDateString(undefined, {
      year: "numeric", month: "long", day: "numeric",
    });
    const rows = [
      ["Booking reference", `#${receipt.booking_id}`],
      ["Member", receipt.member_name],
      ["Email", receipt.member_email || "—"],
      ["Facility", receipt.facility_name],
      ["Date", dateLabel],
      ["Time", receipt.time_slot],
      ["Facility price", formatCurrency(receipt.amountCents)],
      ["Payment option", receipt.payment_method],
      ["Payment status", receipt.payment_status],
    ];
    document.querySelector("#receipt-details").innerHTML = rows.map(([label, value]) => `
      <div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join("");
    document.querySelector("#receipt-status").textContent = receipt.cancelled
      ? "This booking was cancelled. No payment was collected."
      : "Demo receipt only. This is not proof of payment; no money has been collected.";
  }

  function downloadReceipt() {
    if (!latestReceipt) return;
    const dateLabel = new Date(`${latestReceipt.date}T12:00:00`).toLocaleDateString(undefined, {
      year: "numeric", month: "long", day: "numeric",
    });
    const receiptText = [
      "FACILITYBOOK — BOOKING RECEIPT (DEMO)",
      "",
      `Booking reference: #${latestReceipt.booking_id}`,
      `Member: ${latestReceipt.member_name}`,
      `Email: ${latestReceipt.member_email || "—"}`,
      `Facility: ${latestReceipt.facility_name}`,
      `Date: ${dateLabel}`,
      `Time: ${latestReceipt.time_slot}`,
      `Facility price: ${formatCurrency(latestReceipt.amountCents)}`,
      `Payment option: ${latestReceipt.payment_method}`,
      `Payment status: ${latestReceipt.payment_status}`,
      "",
      "DEMO ONLY — the payment option is simulated. No payment was processed or collected.",
      "This receipt summarizes the booking and is not proof of payment.",
    ].join("\r\n");
    const file = new Blob([receiptText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = `facilitybook-receipt-${latestReceipt.booking_id}.txt`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast("Demo receipt downloaded.");
  }

  function storeUser(data) {
    const normalized = {
      ...data,
      token: data.token || data.access_token,
      access_token: data.access_token || data.token,
      user_id: data.user_id || data.user?.user_id || data.user?.id,
      name: data.name || data.user?.name,
      email: data.email || data.user?.email,
      role: data.role || data.user?.role,
    };
    localStorage.setItem(USER_KEY, JSON.stringify(normalized));
    renderNavbar();
  }

  function initAuth() {
    const registerForm = document.querySelector("#register-form");
    const loginForm = document.querySelector("#login-form");
    registerForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(registerForm);
      const payload = Object.fromEntries(form.entries());
      const button = registerForm.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        const session = await api("/auth/register", { method: "POST", body: JSON.stringify(payload) }, true);
        storeUser(session);
        location.href = session.role === "ADMIN" ? "admin.html" : "facilities.html";
      } catch { button.disabled = false; }
    });
    loginForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const payload = Object.fromEntries(new FormData(loginForm).entries());
      const button = loginForm.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        const session = await api("/auth/login", { method: "POST", body: JSON.stringify(payload) }, true);
        storeUser(session);
        location.href = session.role === "ADMIN" ? "admin.html" : "facilities.html";
      } catch { button.disabled = false; }
    });
  }

  async function initAdmin() {
    const stats = document.querySelector("#dashboard-stats");
    if (!stats) return;
    if (user()?.role !== "ADMIN" || !(user()?.token || user()?.access_token)) {
      localStorage.removeItem(USER_KEY);
      location.replace("login.html");
      return;
    }
    const dateInput = document.querySelector("#dashboard-date");
    const facilityForm = document.querySelector("#create-facility-form");
    const facilitiesTable = document.querySelector("#managed-facilities");
    dateInput.value = localDate();
    async function refresh() {
      try {
        const [dashboard, bookings, notifications, facilities] = await Promise.all([
          api(`/dashboard?date=${encodeURIComponent(dateInput.value)}`),
          api("/bookings"),
          api("/notifications"),
          api("/admin/facilities"),
        ]);
        const cards = [
          ["Total Users", dashboard.total_registered_users],
          ["Logged-In Users", dashboard.total_active_users],
          ["Total Bookings", dashboard.total_bookings],
          ["Available Slots", dashboard.available_slots],
          ["Booked Slots", dashboard.booked_slots],
          ["Total Facilities", dashboard.total_facilities],
        ];
        stats.innerHTML = cards.map(([label, value]) => `<article class="card stat-card"><span class="stat-label">${label}</span><strong class="stat-value">${value}</strong></article>`).join("");
        const table = document.querySelector("#admin-bookings");
        table.innerHTML = bookings.length ? bookings.map((booking) => `
          <tr><td>#${booking.id}</td><td>${escapeHtml(booking.user_name)}</td><td>${escapeHtml(booking.facility_name)}</td>
          <td>${escapeHtml(booking.booking_date)} ${escapeHtml(booking.time_slot)}</td>
          <td><span class="badge ${booking.status === "CONFIRMED" ? "badge-available" : "badge-neutral"}">${escapeHtml(booking.status)}</span></td></tr>`).join("") : '<tr><td colspan="5">No bookings to display.</td></tr>';
        const feed = document.querySelector("#notification-feed");
        feed.innerHTML = notifications.length ? notifications.slice(0, 12).map((notification) => `
          <article class="feed-item"><p>${escapeHtml(notification.message)}</p><time>${escapeHtml(notification.created_at)}</time></article>`).join("") : '<p class="empty-state">No notifications yet.</p>';
        facilitiesTable.innerHTML = facilities.length ? facilities.map((facility) => `
          <tr data-facility-id="${facility.id}">
            <td><input class="table-input" aria-label="Facility name" data-name value="${escapeHtml(facility.name)}" required></td>
            <td><input class="table-input" aria-label="Facility description" data-description value="${escapeHtml(facility.description)}"></td>
            <td><input class="table-input price-input" aria-label="Price per booking in rupees" data-price type="number" min="0" step="0.01" value="${(facility.price_cents / 100).toFixed(2)}" required></td>
            <td class="facility-actions"><button class="button button-ghost" data-save-facility="${facility.id}" type="button">Save</button><button class="button button-danger" data-delete-facility="${facility.id}" type="button">Remove</button></td>
          </tr>`).join("") : '<tr><td colspan="4">No facilities yet.</td></tr>';
      } catch (error) {
        stats.innerHTML = `<p class="empty-state">${escapeHtml(error.message)}</p>`;
        facilitiesTable.innerHTML = `<tr><td colspan="4">${escapeHtml(error.message)}</td></tr>`;
      }
    }
    facilityForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const formData = new FormData(facilityForm);
      const price = Number(formData.get("price"));
      if (!Number.isFinite(price) || price < 0) {
        toast("Enter a valid non-negative facility price.", true);
        return;
      }
      const button = facilityForm.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        await api("/admin/facilities", {
          method: "POST",
          body: JSON.stringify({
            name: formData.get("name"),
            description: formData.get("description"),
            price_cents: Math.round(price * 100),
          }),
        }, true);
        facilityForm.reset();
        await refresh();
      } catch { /* The error is shown by the shared API handler. */ }
      finally { button.disabled = false; }
    });
    facilitiesTable.addEventListener("click", async (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      const row = button.closest("[data-facility-id]");
      if (!row) return;
      const facilityId = Number(row.dataset.facilityId);
      button.disabled = true;
      try {
        if (button.hasAttribute("data-delete-facility")) {
          if (!window.confirm("Remove this facility? This cannot be done if it has booking history.")) {
            button.disabled = false;
            return;
          }
          await api(`/admin/facilities/${facilityId}`, { method: "DELETE" }, true);
        } else if (button.hasAttribute("data-save-facility")) {
          const price = Number(row.querySelector("[data-price]").value);
          if (!Number.isFinite(price) || price < 0) {
            toast("Enter a valid non-negative facility price.", true);
            button.disabled = false;
            return;
          }
          await api(`/admin/facilities/${facilityId}`, {
            method: "PATCH",
            body: JSON.stringify({
              name: row.querySelector("[data-name]").value,
              description: row.querySelector("[data-description]").value,
              price_cents: Math.round(price * 100),
            }),
          }, true);
        } else {
          return;
        }
        await refresh();
      } catch { button.disabled = false; }
    });
    dateInput.addEventListener("change", refresh);
    document.querySelector("#refresh-dashboard").addEventListener("click", refresh);
    await refresh();
  }

  function initContact() {
    const form = document.querySelector("#contact-form");
    if (!form) return;
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        await api("/contact", {
          method: "POST",
          body: JSON.stringify(Object.fromEntries(new FormData(form).entries())),
        }, true);
        form.reset();
      } catch { /* The error is shown by the shared API handler. */ }
      finally { button.disabled = false; }
    });
  }

  renderNavbar();
  loadFacilities();
  initFacilitiesPage();
  initAuth();
  initAdmin();
  initContact();
})();
