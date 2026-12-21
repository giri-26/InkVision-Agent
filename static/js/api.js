window.DRAApi = {
  async request(url, options = {}) {
    let response;
    try {
      response = await fetch(url, options);
    } catch (_error) {
      throw new Error("Could not connect to the local server. Check that Flask is running.");
    }
    const contentType = response.headers.get("content-type") || "";
    let body = null;
    if (contentType.includes("application/json")) {
      try { body = await response.json(); } catch (_error) { body = null; }
    }
    if (!response.ok) {
      const message = body?.error?.message || `Request failed (HTTP ${response.status}).`;
      throw new Error(message);
    }
    return { response, body };
  },
  async upload(file) {
    const data = new FormData();
    data.append("file", file);
    const { body } = await this.request("/api/documents", { method: "POST", body: data });
    if (!body?.document?.id) throw new Error("The server response did not include a document ID.");
    return body.document;
  },
  async languages() {
    const { body } = await this.request("/api/languages");
    return body?.languages || [];
  },
  async ocr(id, language, source) {
    const { body } = await this.request(`/api/documents/${encodeURIComponent(id)}/ocr`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language, source })
    });
    return body?.result;
  },
  async bold(id) {
    const { body } = await this.request(`/api/documents/${encodeURIComponent(id)}/bold`, { method: "POST" });
    return body?.bold;
  },
  async download(url) {
    const { response } = await this.request(url);
    const type = response.headers.get("content-type") || "";
    if (type.includes("text/html") || type.includes("application/json")) {
      throw new Error("The server returned an error page instead of a file.");
    }
    return response.blob();
  }
};
