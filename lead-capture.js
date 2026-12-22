(() => {
  "use strict";

  const EVENTSIQ_SUBMISSION_URL = "https://app.eventsiq.io/api/public/submissions";
  const originalFetch = window.fetch.bind(window);

  function requestUrl(input) {
    if (typeof input === "string") return input;
    if (input instanceof URL) return input.href;
    return input && typeof input.url === "string" ? input.url : "";
  }

  function submissionPayload(init) {
    if (!init || typeof init.body !== "string") return null;
    try {
      const payload = JSON.parse(init.body);
      const data = payload && payload.data;
      if (!data || !data.fullname || !data.phone || !data.email) return null;
      return payload;
    } catch {
      return null;
    }
  }

  async function copySuccessfulLead(response, eventsiqPayload) {
    try {
      const eventsiqResponse = await response.clone().json().catch(() => ({}));
      if (!response.ok || eventsiqResponse.success === false) return;

      await originalFetch("/api/leads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        keepalive: true,
        body: JSON.stringify({
          eventsiq: eventsiqPayload,
          eventsiqResponse,
          pageUrl: window.location.href,
          referrer: document.referrer,
          query: Object.fromEntries(new URLSearchParams(window.location.search)),
        }),
      });
    } catch (error) {
      console.error("Lead archive failed", error);
    }
  }

  window.fetch = async function solarResolutionFetch(input, init) {
    const payload = requestUrl(input) === EVENTSIQ_SUBMISSION_URL
      ? submissionPayload(init)
      : null;
    const response = await originalFetch(input, init);
    if (payload) void copySuccessfulLead(response, payload);
    return response;
  };
})();
