(function () {
  const TOKEN_KEY = "routePlannerToken";
  let currentUser = null;

  function ensureToastContainer() {
    let container = document.getElementById("toastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "toastContainer";
      container.className = "toast-stack";
      document.body.appendChild(container);
    }
    return container;
  }

  function notify(message, type = "info", title = "") {
    const container = ensureToastContainer();
    const toast = document.createElement("div");
    toast.className = `toast toast--${type}`;
    const heading = title || ({
      success: "Готово",
      warning: "Внимание",
      danger: "Ошибка",
      info: "Сообщение",
    }[type] || "Сообщение");
    toast.innerHTML = `<strong>${heading}</strong><span>${message}</span>`;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 4200);
  }

  function getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }

  function setToken(token) {
    localStorage.setItem(TOKEN_KEY, token);
  }

  function clearToken() {
    localStorage.removeItem(TOKEN_KEY);
    currentUser = null;
    updateAuthUI();
  }

  async function apiFetch(url, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = getToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }

    return fetch(url, { ...options, headers });
  }

  function updateAuthUI() {
    const guestBlocks = document.querySelectorAll("[data-auth-guest]");
    const userBlocks = document.querySelectorAll("[data-auth-user]");
    const nameTargets = document.querySelectorAll("[data-user-name]");
    const emailTargets = document.querySelectorAll("[data-user-email]");
    const avatarTargets = document.querySelectorAll("[data-user-avatar]");

    const isAuthenticated = Boolean(currentUser);
    guestBlocks.forEach((node) => node.classList.toggle("hidden", isAuthenticated));
    userBlocks.forEach((node) => node.classList.toggle("hidden", !isAuthenticated));

    if (!currentUser) {
      return;
    }

    nameTargets.forEach((node) => {
      node.textContent = currentUser.name;
    });
    emailTargets.forEach((node) => {
      node.textContent = currentUser.email;
    });
    avatarTargets.forEach((node) => {
      node.textContent = currentUser.name.slice(0, 1).toUpperCase();
    });
  }

  async function refreshUser() {
    const token = getToken();
    if (!token) {
      currentUser = null;
      updateAuthUI();
      return null;
    }

    try {
      const response = await apiFetch("/api/auth/me");
      if (!response.ok) {
        clearToken();
        return null;
      }
      const payload = await response.json();
      currentUser = payload.user;
      updateAuthUI();
      return currentUser;
    } catch (error) {
      clearToken();
      return null;
    }
  }

  function bindLogoutButtons() {
    document.querySelectorAll('[data-action="logout"]').forEach((button) => {
      button.addEventListener("click", () => {
        clearToken();
        notify("Вы вышли из профиля.", "success", "Сессия завершена");
        window.location.href = "/";
      });
    });
  }

  function bindLoginForm() {
    const form = document.getElementById("loginForm");
    if (!form) {
      return;
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const payload = {
        email: form.email.value.trim(),
        password: form.password.value,
      };

      try {
        const response = await fetch("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.detail || "Не удалось выполнить вход.");
        }

        setToken(data.access_token);
        currentUser = data.user;
        updateAuthUI();
        notify("Добро пожаловать обратно.", "success", "Вход выполнен");
        window.location.href = "/app";
      } catch (error) {
        notify(error.message, "danger", "Ошибка входа");
      }
    });
  }

  function bindRegisterForm() {
    const form = document.getElementById("registerForm");
    if (!form) {
      return;
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const payload = {
        name: form.name.value.trim(),
        email: form.email.value.trim(),
        password: form.password.value,
      };

      if (payload.password.length < 8) {
        notify("Пароль должен содержать минимум 8 символов.", "warning", "Проверьте пароль");
        return;
      }

      try {
        const response = await fetch("/api/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.detail || "Не удалось зарегистрироваться.");
        }

        setToken(data.access_token);
        currentUser = data.user;
        updateAuthUI();
        notify("Профиль создан. Можно строить маршруты и сохранять статистику.", "success", "Регистрация завершена");
        window.location.href = "/app";
      } catch (error) {
        notify(error.message, "danger", "Ошибка регистрации");
      }
    });
  }

  async function bindProfilePage() {
    const profilePage = document.getElementById("profilePage");
    if (!profilePage) {
      return;
    }

    const user = await refreshUser();
    if (!user) {
      notify("Для просмотра профиля нужно войти в систему.", "warning", "Требуется вход");
      window.location.href = "/login";
      return;
    }

    try {
      const response = await apiFetch("/api/stats/me");
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Не удалось получить статистику.");
      }

      document.getElementById("profileName").textContent = user.name;
      document.getElementById("profileEmail").textContent = user.email;
      document.getElementById("statRoutesBuilt").textContent = data.stats.routes_built;
      document.getElementById("statClientsVisited").textContent = data.stats.total_clients_visited;
      document.getElementById("statDistance").textContent = `${data.stats.total_distance.toFixed(1)} км`;
      document.getElementById("statTime").textContent = `${data.stats.total_time} мин`;
    } catch (error) {
      notify(error.message, "danger", "Ошибка загрузки профиля");
    }
  }

  window.routePlannerNotify = notify;
  window.RoutePlannerAuth = {
    getToken,
    setToken,
    clearToken,
    apiFetch,
    refreshUser,
    getCurrentUser: function () {
      return currentUser;
    },
  };

  document.addEventListener("DOMContentLoaded", async () => {
    bindLogoutButtons();
    bindLoginForm();
    bindRegisterForm();
    await refreshUser();
    await bindProfilePage();
  });
})();

(function () {
  const state = {
    map: null,
    ymapsReady: false,
    clientMarkers: [],
    routeObjects: [],
    startMarker: null,
    mapEnabled: false,
    mapContainer: null,
    fallbackNode: null,
  };

  function showFallback(message) {
    if (!state.fallbackNode) {
      return;
    }
    state.fallbackNode.innerHTML = `<div><strong>Карта недоступна</strong><span>${message}</span></div>`;
    state.fallbackNode.classList.add("visible");
  }

  function hideFallback() {
    if (state.fallbackNode) {
      state.fallbackNode.classList.remove("visible");
    }
  }

  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function loadYandexScript(apiKey) {
    if (window.ymaps) {
      return Promise.resolve();
    }

    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = `https://api-maps.yandex.ru/2.1/?apikey=${encodeURIComponent(apiKey)}&lang=ru_RU`;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error("Не удалось загрузить Яндекс.Карты."));
      document.head.appendChild(script);
    });
  }

  function readyYmaps() {
    return new Promise((resolve) => {
      window.ymaps.ready(resolve);
    });
  }

  async function init(config) {
    state.mapContainer = document.getElementById("map");
    state.fallbackNode = document.getElementById("mapFallback");
    if (!state.mapContainer) {
      return { enabled: false };
    }

    if (!config.map_enabled || !config.yandex_maps_api_key) {
      showFallback("Ключ Яндекс.Карт не задан или недоступен. Проверьте конфиг приложения.");
      state.mapEnabled = false;
      return { enabled: false };
    }

    try {
      await loadYandexScript(config.yandex_maps_api_key);
      await readyYmaps();
      state.map = new window.ymaps.Map("map", {
        center: [47.222078, 39.720358],
        zoom: 11,
        controls: ["zoomControl", "typeSelector", "fullscreenControl"],
      });
      state.ymapsReady = true;
      state.mapEnabled = true;
      hideFallback();
      return { enabled: true };
    } catch (error) {
      state.mapEnabled = false;
      showFallback(error.message);
      return { enabled: false };
    }
  }

  function canGeocode() {
    return state.mapEnabled && state.ymapsReady && Boolean(window.ymaps);
  }

  function hasMap() {
    return Boolean(state.mapEnabled && state.map);
  }

  function clearMarkers() {
    if (!hasMap()) {
      return;
    }
    state.clientMarkers.forEach((marker) => state.map.geoObjects.remove(marker));
    state.clientMarkers = [];
  }

  function clearRoute() {
    if (!hasMap()) {
      return;
    }
    state.routeObjects.forEach((item) => state.map.geoObjects.remove(item));
    state.routeObjects = [];
  }

  function clearAll() {
    clearMarkers();
    clearRoute();
    if (hasMap() && state.startMarker) {
      state.map.geoObjects.remove(state.startMarker);
      state.startMarker = null;
    }
  }

  function buildFallbackPolyline(path) {
    const line = new window.ymaps.Polyline(path, {}, {
      strokeColor: "#7c3aed",
      strokeWidth: 5,
      strokeOpacity: 0.82,
    });
    state.map.geoObjects.add(line);
    state.routeObjects.push(line);
    return { mode: "polyline" };
  }

  function buildRoadRoute(path) {
    return new Promise((resolve) => {
      const multiRoute = new window.ymaps.multiRouter.MultiRoute(
        {
          referencePoints: path,
          params: { routingMode: "auto" },
        },
        {
          boundsAutoApply: false,
          wayPointVisible: false,
          viaPointVisible: false,
          routeActiveStrokeWidth: 6,
          routeActiveStrokeColor: "#7c3aed",
          routeStrokeStyle: "solid",
          pinVisible: false,
        }
      );

      let settled = false;

      const settle = (payload) => {
        if (settled) {
          return;
        }
        settled = true;
        resolve(payload);
      };

      multiRoute.model.events.add("requestsuccess", () => {
        if (settled) {
          return;
        }
        state.map.geoObjects.add(multiRoute);
        state.routeObjects.push(multiRoute);
        settle({ mode: "roads" });
      });

      multiRoute.model.events.add("requesterror", () => {
        if (settled) {
          return;
        }
        settle(buildFallbackPolyline(path));
      });

      setTimeout(() => {
        if (!settled) {
          settle(buildFallbackPolyline(path));
        }
      }, 8000);
    });
  }

  function fitMap() {
    if (!hasMap()) {
      return;
    }
    const bounds = state.map.geoObjects.getBounds();
    if (bounds) {
      state.map.setBounds(bounds, { checkZoomRange: true, zoomMargin: 48 });
    }
  }

  function renderClients(clients) {
    if (!hasMap()) {
      return;
    }
    clearMarkers();
    clearRoute();

    clients
      .filter((client) => Number.isFinite(client.latitude) && Number.isFinite(client.longitude))
      .forEach((client) => {
        const marker = new window.ymaps.Placemark(
          [client.latitude, client.longitude],
          {
            balloonContent: `<strong>${client.address}</strong><br>Приоритет: ${client.priority}<br>Окно: ${client.work_start}–${client.work_end}`,
            hintContent: client.address,
          },
          {
            preset: "islands#blueCircleDotIcon",
            iconColor: client.priority === "VIP" ? "#7c3aed" : "#a855f7",
          }
        );
        state.map.geoObjects.add(marker);
        state.clientMarkers.push(marker);
      });

    fitMap();
  }

  function setStartLocation(location) {
    if (!location || !Number.isFinite(location.latitude) || !Number.isFinite(location.longitude)) {
      return;
    }
    if (!hasMap()) {
      return;
    }

    if (state.startMarker) {
      state.map.geoObjects.remove(state.startMarker);
    }

    state.startMarker = new window.ymaps.Placemark(
      [location.latitude, location.longitude],
      {
        balloonContent: `<strong>Старт маршрута</strong><br>${location.address}`,
        hintContent: "Старт маршрута",
      },
      { preset: "islands#violetCircleDotIcon" }
    );

    state.map.geoObjects.add(state.startMarker);
    state.map.setCenter([location.latitude, location.longitude], 13, { duration: 180 });
  }

  async function geocodeAddress(address) {
    if (!canGeocode() || !address) {
      return null;
    }

    const attempts = [address, address.includes("Ростов-на-Дону") ? address : `Ростов-на-Дону, ${address}`];

    for (const query of attempts) {
      try {
        const result = await window.ymaps.geocode(query, {
          results: 1,
          boundedBy: [[47.1, 39.58], [47.34, 39.88]],
        });
        const first = result.geoObjects.get(0);
        if (first) {
          const [latitude, longitude] = first.geometry.getCoordinates();
          return { latitude, longitude, address: first.getAddressLine() };
        }
      } catch (error) {
        continue;
      }
    }

    return null;
  }

  async function geocodeMissingClients(clients, onProgress) {
    if (!canGeocode()) {
      return {
        updated: 0,
        failed: clients.filter((client) => client.latitude == null || client.longitude == null).length,
        warnings: ["Яндекс.Карты недоступны: адреса без координат не были геокодированы."],
      };
    }

    let updated = 0;
    let failed = 0;
    const warnings = [];
    const missingClients = clients.filter((client) => client.latitude == null || client.longitude == null);

    for (let index = 0; index < missingClients.length; index += 1) {
      const client = missingClients[index];
      const result = await geocodeAddress(client.address);
      if (result) {
        client.latitude = result.latitude;
        client.longitude = result.longitude;
        updated += 1;
      } else {
        failed += 1;
        warnings.push(`Не удалось определить координаты для адреса: ${client.address}`);
      }
      if (typeof onProgress === "function") {
        onProgress({ current: index + 1, total: missingClients.length, updated, failed });
      }
      await delay(120);
    }

    return { updated, failed, warnings };
  }

  async function renderRoute(route, startLocation) {
    if (!hasMap()) {
      return { mode: "none" };
    }

    clearMarkers();
    clearRoute();
    if (startLocation) {
      setStartLocation(startLocation);
    }

    const path = [];
    if (startLocation && Number.isFinite(startLocation.latitude) && Number.isFinite(startLocation.longitude)) {
      path.push([startLocation.latitude, startLocation.longitude]);
    }

    route.forEach((stop) => {
      if (!Number.isFinite(stop.client.latitude) || !Number.isFinite(stop.client.longitude)) {
        return;
      }
      path.push([stop.client.latitude, stop.client.longitude]);

      const marker = new window.ymaps.Placemark(
        [stop.client.latitude, stop.client.longitude],
        {
          balloonContent: `
            <strong>${stop.order}. ${stop.client.address}</strong><br>
            Приоритет: ${stop.client.priority}<br>
            Прибытие: ${stop.arrival_time}<br>
            Выезд: ${stop.departure_time}
          `,
          hintContent: `${stop.order}. ${stop.client.address}`,
        },
        {
          preset: "islands#blueCircleDotIcon",
          iconColor: stop.client.priority === "VIP" ? "#7c3aed" : "#c084fc",
        }
      );
      state.map.geoObjects.add(marker);
      state.routeObjects.push(marker);
    });

    let routeBuildResult = { mode: "markers" };
    if (path.length >= 2) {
      routeBuildResult = await buildRoadRoute(path);
    }

    fitMap();
    return routeBuildResult;
  }

  window.RoutePlannerMap = {
    init,
    canGeocode,
    hasMap,
    renderClients,
    setStartLocation,
    geocodeAddress,
    geocodeMissingClients,
    renderRoute,
    clearRoute,
    clearAll,
  };
})();

(function () {
  const state = {
    config: null,
    clients: [],
    warnings: [],
    startLocation: null,
    lastRoute: null,
    startMode: "office",
  };

  const elements = {};

  function notify(message, type = "info", title = "") {
    if (window.routePlannerNotify) {
      window.routePlannerNotify(message, type, title);
    }
  }

  function $(id) {
    return document.getElementById(id);
  }

  function cacheElements() {
    elements.fileInput = $("fileInput");
    elements.fileName = $("fileName");
    elements.fileStatus = $("fileStatus");
    elements.clearFile = $("clearFile");
    elements.loadTestData = $("loadTestData");
    elements.startAddress = $("startAddress");
    elements.findAddress = $("findAddress");
    elements.startTime = $("startTime");
    elements.visitDuration = $("visitDuration");
    elements.buildRoute = $("buildRoute");
    elements.clearRoute = $("clearRoute");
    elements.clientStats = $("clientStats");
    elements.warningBox = $("warningBox");
    elements.warningList = $("warningList");
    elements.summaryEmpty = $("summaryEmpty");
    elements.summaryGrid = $("summaryGrid");
    elements.routeList = $("routeList");
    elements.skippedList = $("skippedList");
    elements.routeCounter = $("routeCounter");
    elements.startStatus = $("startStatus");
    elements.mapStatus = $("mapStatus");
    elements.modeCards = Array.from(document.querySelectorAll("[data-start-card]"));
  }

  function setFileStatus(message) {
    if (elements.fileStatus) {
      elements.fileStatus.textContent = message;
    }
  }

  function appendWarnings(newWarnings) {
    state.warnings = [...new Set([...state.warnings, ...newWarnings])];
    renderWarnings();
  }

  function renderWarnings() {
    if (!elements.warningBox || !elements.warningList) {
      return;
    }
    if (!state.warnings.length) {
      elements.warningBox.classList.remove("visible");
      elements.warningList.innerHTML = "";
      return;
    }

    elements.warningBox.classList.add("visible");
    elements.warningList.innerHTML = state.warnings.map((warning) => `<li>${warning}</li>`).join("");
  }

  function renderClientStats() {
    if (!elements.clientStats) {
      return;
    }

    if (!state.clients.length) {
      elements.clientStats.innerHTML = `
        <div class="empty-state">
          Загрузите CSV/XLSX, чтобы увидеть клиентов на карте и запустить расчёт.
        </div>
      `;
      return;
    }

    const withCoords = state.clients.filter((client) => Number.isFinite(client.latitude) && Number.isFinite(client.longitude)).length;
    const vip = state.clients.filter((client) => client.priority === "VIP").length;
    const missingCoords = state.clients.length - withCoords;

    elements.clientStats.innerHTML = `
      <div class="stats-grid">
        <div class="stat-card"><span>Клиентов</span><strong>${state.clients.length}</strong></div>
        <div class="stat-card"><span>С координатами</span><strong>${withCoords}</strong></div>
        <div class="stat-card"><span>VIP</span><strong>${vip}</strong></div>
        <div class="stat-card"><span>Нужно геокодировать</span><strong>${missingCoords}</strong></div>
      </div>
    `;
  }

  function renderSummary(routePayload) {
    if (!routePayload || !routePayload.summary) {
      elements.summaryEmpty.classList.remove("hidden");
      elements.summaryGrid.classList.add("hidden");
      elements.routeList.innerHTML = "";
      elements.skippedList.innerHTML = "";
      elements.routeCounter.textContent = "Нет построенного маршрута";
      return;
    }

    const summary = routePayload.summary;
    elements.summaryEmpty.classList.add("hidden");
    elements.summaryGrid.classList.remove("hidden");
    elements.summaryGrid.innerHTML = `
      <div class="stat-card"><span>Клиентов в выборке</span><strong>${summary.total_clients}</strong></div>
      <div class="stat-card"><span>В маршруте</span><strong>${summary.visited_clients}</strong></div>
      <div class="stat-card"><span>Общая дистанция</span><strong>${summary.total_distance.toFixed(1)} км</strong></div>
      <div class="stat-card"><span>Общее время</span><strong>${summary.total_time} мин</strong></div>
      <div class="stat-card"><span>Пропущено</span><strong>${summary.skipped_clients}</strong></div>
    `;

    elements.routeCounter.textContent = `${routePayload.route.length} остановок в маршруте`;
    elements.routeList.innerHTML = routePayload.route.map((stop) => `
      <li class="route-item">
        <div class="route-item-head">
          <div style="display:flex; gap:12px; align-items:flex-start;">
            <div class="route-order">${stop.order}</div>
            <div>
              <p class="route-address">${stop.client.address}</p>
              <p class="route-meta">Прибытие: ${stop.arrival_time} · Выезд: ${stop.departure_time} · От предыдущей точки: ${stop.distance_from_previous.toFixed(1)} км / ${stop.travel_time_from_previous} мин</p>
            </div>
          </div>
          <span class="badge ${stop.client.priority === "VIP" ? "vip" : "standard"}">${stop.client.priority}</span>
        </div>
      </li>
    `).join("");

    elements.skippedList.innerHTML = routePayload.skipped.map((item) => `
      <li class="skipped-item">
        <div class="skipped-item-head">
          <p class="skipped-address">${item.client.address}</p>
          <span class="badge standard">${item.client.priority}</span>
        </div>
        <p class="skipped-reason">${item.reason}</p>
      </li>
    `).join("");
  }

  function setStartMode(mode) {
    state.startMode = mode;
    elements.modeCards.forEach((card) => {
      const input = card.querySelector("input");
      const active = input && input.value === mode;
      card.classList.toggle("active", active);
      if (active && input) {
        input.checked = true;
      }
    });
  }

  function updateStartStatus(text) {
    if (elements.startStatus) {
      elements.startStatus.textContent = text;
    }
  }

  function setStartLocation(location, sourceLabel) {
    state.startLocation = location;
    const label = sourceLabel || location.address;
    updateStartStatus(label);
    if (window.RoutePlannerMap) {
      window.RoutePlannerMap.setStartLocation(location);
    }
  }

  async function fetchConfig() {
    const response = await fetch("/api/config");
    state.config = await response.json();
    elements.startTime.value = "09:00";
    elements.visitDuration.value = state.config.default_visit_duration;
  }

  async function initMap() {
    const result = await window.RoutePlannerMap.init(state.config);
    const message = result.enabled
      ? "Яндекс.Карта загружена. Можно уточнять адреса прямо с фронта."
      : "Карта отключена: маршрут можно считать, но геокодирование и визуализация недоступны.";
    elements.mapStatus.textContent = message;
  }

  async function setOfficeStart() {
    const office = state.config.office_location;
    setStartLocation(office, `Офис компании: ${office.address}`);
  }

  async function useCurrentLocation() {
    if (!navigator.geolocation) {
      notify("Браузер не поддерживает геолокацию.", "warning", "Нет геолокации");
      return;
    }

    notify("Определяем текущее местоположение...", "info", "Геолокация");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setStartLocation(
          {
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
            address: "Моё местоположение",
          },
          "Старт: моё местоположение"
        );
        notify("Стартовая точка обновлена по геолокации.", "success", "Готово");
      },
      () => {
        notify("Не удалось получить геолокацию. Разрешите доступ в браузере.", "warning", "Геолокация недоступна");
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  async function geocodeManualAddress() {
    const address = elements.startAddress.value.trim();
    if (!address) {
      notify("Введите адрес старта, например: ул. Пушкинская, 1.", "warning", "Пустое поле");
      return;
    }

    if (!window.RoutePlannerMap.canGeocode()) {
      notify("Геокодирование сейчас недоступно.", "warning", "Нет карты");
      return;
    }

    notify("Ищем адрес на карте...", "info", "Поиск адреса");
    const location = await window.RoutePlannerMap.geocodeAddress(address);
    if (!location) {
      notify("Адрес не найден. Уточните ввод и повторите попытку.", "danger", "Адрес не найден");
      return;
    }

    setStartLocation(location, `Старт: ${location.address}`);
    notify("Адрес найден и установлен как старт маршрута.", "success", "Старт обновлён");
  }

  async function geocodeClientsIfNeeded() {
    const clientsWithoutCoords = state.clients.filter((client) => client.latitude == null || client.longitude == null);
    if (!clientsWithoutCoords.length) {
      return;
    }

    if (!window.RoutePlannerMap.canGeocode()) {
      appendWarnings([`У ${clientsWithoutCoords.length} адресов нет координат. Без карты они останутся пропущенными.`]);
      return;
    }

    setFileStatus(`Уточняем координаты для ${clientsWithoutCoords.length} адресов...`);
    const geocodeResult = await window.RoutePlannerMap.geocodeMissingClients(state.clients, (progress) => {
      setFileStatus(`Геокодирование ${progress.current}/${progress.total} · найдено ${progress.updated} · пропущено ${progress.failed}`);
    });

    if (geocodeResult.warnings.length) {
      appendWarnings(geocodeResult.warnings);
    }

    setFileStatus(`Файл обработан: ${state.clients.length} клиентов.`);
    renderClientStats();
    window.RoutePlannerMap.renderClients(state.clients);
  }

  async function uploadFile(file) {
    state.warnings = [];
    renderWarnings();
    const formData = new FormData();
    formData.append("file", file);
    setFileStatus("Загружаем файл...");

    try {
      const response = await fetch("/api/upload", { method: "POST", body: formData });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Не удалось загрузить файл.");
      }

      state.clients = data.clients;
      state.warnings = data.warnings || [];
      elements.fileName.textContent = file.name;
      renderWarnings();
      renderClientStats();
      notify(`Загружено ${state.clients.length} клиентов.`, "success", "Файл обработан");
      await geocodeClientsIfNeeded();
      window.RoutePlannerMap.renderClients(state.clients);
      renderSummary(null);
    } catch (error) {
      state.clients = [];
      renderClientStats();
      renderSummary(null);
      notify(error.message, "danger", "Ошибка загрузки");
      setFileStatus("Файл не загружен.");
    }
  }

  async function loadTestData() {
    setFileStatus("Загружаем тестовые данные...");
    try {
      const response = await fetch("/api/test-data");
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Не удалось загрузить тестовые данные.");
      }

      state.clients = data.clients;
      state.warnings = data.warnings || [];
      elements.fileName.textContent = "test_data.csv";
      renderWarnings();
      renderClientStats();
      await geocodeClientsIfNeeded();
      window.RoutePlannerMap.renderClients(state.clients);
      renderSummary(null);
      notify("Тестовые адреса загружены.", "success", "Демо-режим");
      setFileStatus("Тестовые данные готовы.");
    } catch (error) {
      notify(error.message, "danger", "Ошибка загрузки данных");
      setFileStatus("Не удалось загрузить тестовые данные.");
    }
  }

  function clearRouteOnly() {
    state.lastRoute = null;
    renderSummary(null);
    if (window.RoutePlannerMap) {
      window.RoutePlannerMap.clearRoute();
      window.RoutePlannerMap.renderClients(state.clients);
      if (state.startLocation) {
        window.RoutePlannerMap.setStartLocation(state.startLocation);
      }
    }
  }

  function clearAllData() {
    state.clients = [];
    state.warnings = [];
    state.lastRoute = null;
    elements.fileInput.value = "";
    elements.fileName.textContent = "Файл не выбран";
    setFileStatus("Ожидаем CSV или XLSX до 5 MB.");
    renderWarnings();
    renderClientStats();
    renderSummary(null);
    if (window.RoutePlannerMap) {
      window.RoutePlannerMap.clearAll();
      if (state.startLocation) {
        window.RoutePlannerMap.setStartLocation(state.startLocation);
      }
    }
  }

  async function buildRoute() {
    if (!state.clients.length) {
      notify("Сначала загрузите файл с адресами.", "warning", "Нет клиентов");
      return;
    }

    if (!state.startLocation) {
      notify("Выберите стартовую точку маршрута.", "warning", "Нет старта");
      return;
    }

    if (state.clients.some((client) => client.latitude == null || client.longitude == null)) {
      await geocodeClientsIfNeeded();
    }

    const payload = {
      clients: state.clients,
      start_time: elements.startTime.value || "09:00",
      visit_duration: Number(elements.visitDuration.value) || state.config.default_visit_duration,
      start_location: state.startLocation,
    };

    notify("Строим оптимальный маршрут...", "info", "Расчёт");
    try {
      const response = await fetch("/api/optimize-route", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Не удалось построить маршрут.");
      }

      state.lastRoute = data;
      renderSummary(data);
      const routeRenderResult = await window.RoutePlannerMap.renderRoute(data.route, state.startLocation);
      if (data.skipped.length) {
        notify(`Маршрут построен, но ${data.skipped.length} точек пропущены из-за ограничений.`, "warning", "Маршрут готов");
      } else if (routeRenderResult && routeRenderResult.mode === "polyline") {
        notify("Маршрут рассчитан, но Яндекс не отдал путь по дорогам. Показан запасной вариант по прямым отрезкам.", "warning", "Маршрут готов");
      } else {
        notify("Маршрут готов.", "success", "Оптимизация завершена");
      }

      if (window.RoutePlannerAuth && window.RoutePlannerAuth.getToken()) {
        await window.RoutePlannerAuth.apiFetch("/api/stats/route", {
          method: "POST",
          body: JSON.stringify({ summary: data.summary }),
        });
      }
    } catch (error) {
      notify(error.message, "danger", "Ошибка оптимизации");
    }
  }

  function bindEvents() {
    elements.fileInput.addEventListener("change", (event) => {
      const [file] = event.target.files || [];
      if (!file) {
        return;
      }
      uploadFile(file);
    });

    elements.clearFile.addEventListener("click", clearAllData);
    elements.loadTestData.addEventListener("click", loadTestData);
    elements.findAddress.addEventListener("click", geocodeManualAddress);
    elements.buildRoute.addEventListener("click", buildRoute);
    elements.clearRoute.addEventListener("click", clearRouteOnly);

    elements.modeCards.forEach((card) => {
      card.addEventListener("click", async () => {
        const input = card.querySelector("input");
        if (!input) {
          return;
        }
        setStartMode(input.value);
        if (input.value === "office") {
          await setOfficeStart();
        } else if (input.value === "current") {
          await useCurrentLocation();
        } else {
          updateStartStatus("Введите адрес вручную и нажмите «Найти адрес на карте».");
          elements.startAddress.focus();
        }
      });
    });
  }

  async function initPlannerPage() {
    cacheElements();
    renderClientStats();
    renderSummary(null);
    bindEvents();
    await fetchConfig();
    await initMap();
    setStartMode("office");
    await setOfficeStart();
    setFileStatus("Ожидаем CSV или XLSX до 5 MB.");
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (!document.getElementById("plannerApp")) {
      return;
    }

    initPlannerPage().catch((error) => {
      notify(error.message || "Не удалось инициализировать приложение.", "danger", "Ошибка запуска");
    });
  });
})();
