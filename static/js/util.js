window.DRAUtil = {
  formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  },
  showMessage(element, message, kind = "info") {
    element.textContent = message;
    element.className = `message ${kind}`;
  },
  clearMessage(element) {
    element.textContent = "";
    element.className = "message hidden";
  },
  makeElement(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
};
