(() => {
  const $ = (id) => document.getElementById(id);
  const fileInput = $("file-input"), dropZone = $("drop-zone"), selected = $("selected-file");
  const restoreButton = $("restore-button"), uploadMessage = $("upload-message");
  const results = $("results"), ocrMessage = $("ocr-message");
  const extractedText = $("extracted-text");
  const maxBytes = Number(document.querySelector(".drop-zone small").textContent.match(/Maximum\s+(\d+)\s+MB/i)?.[1] || 10) * 1024 * 1024;
  const allowed = new Set(["png","jpg","jpeg","webp","bmp","tif","tiff"]);
  let chosenFile = null, currentDocument = null, previewUrl = null, isBusy = false;
  let boldImageUrl = null, isBoldApplied = false;

  function setBusy(value) {
    isBusy = value;
    document.body.classList.toggle("busy", value);
    restoreButton.disabled = value || !chosenFile;
    $("ocr-button").disabled = value || !currentDocument;
    $("bold-image-button").disabled = value || !currentDocument;
    $("remove-file").disabled = value;
    $("reset-button").disabled = value;
  }
  function extractedPlainText() { return extractedText.textContent ?? ""; }
  function setChosenFile(file) {
    DRAUtil.clearMessage(uploadMessage);
    if (!file) return;
    const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
    if (!allowed.has(ext)) return DRAUtil.showMessage(uploadMessage, "Choose a supported image file.", "error");
    if (file.size === 0) return DRAUtil.showMessage(uploadMessage, "The selected file is empty.", "error");
    if (file.size > maxBytes) return DRAUtil.showMessage(uploadMessage, "The file exceeds the upload limit.", "error");
    chosenFile = file;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = URL.createObjectURL(file);
    $("file-thumb").src = previewUrl;
    $("file-name").textContent = file.name;
    $("file-size").textContent = DRAUtil.formatBytes(file.size);
    selected.classList.remove("hidden");
    restoreButton.disabled = isBusy;
  }
  function clearChosen() {
    chosenFile = null; fileInput.value = ""; selected.classList.add("hidden");
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null; $("file-thumb").removeAttribute("src"); restoreButton.disabled = true;
  }
  function setImage(imgId, noteId, url) {
    const img = $(imgId), note = $(noteId);
    img.classList.remove("hidden"); note.classList.add("hidden");
    img.onload = () => { img.classList.remove("hidden"); note.classList.add("hidden"); };
    img.onerror = () => { img.classList.add("hidden"); note.classList.remove("hidden"); };
    img.src = url;
  }
  function downloadUrl(url, name) {
    return DRAApi.download(url).then(blob => {
      const temp = URL.createObjectURL(blob), link = document.createElement("a");
      link.href = temp; link.download = name; document.body.appendChild(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(temp), 1000);
    });
  }
  function renderQuality(container, before, after) {
    container.replaceChildren();
    const table = document.createElement("table"); table.className = "metric-table";
    const metrics = [["Blur / edge score","blur_score"],["Contrast","contrast"],["Brightness","brightness"],["Noise indicator","noise_score"],["Text clarity","text_clarity"]];
    const tbody = document.createElement("tbody");
    metrics.forEach(([label,key]) => {
      const row = document.createElement("tr");
      const name = DRAUtil.makeElement("td", label);
      const value = DRAUtil.makeElement("td", `${before?.[key] ?? "—"} → ${after?.[key] ?? "—"}`);
      row.append(name,value); tbody.append(row);
    });
    table.append(tbody); container.append(table);
    const issues = before?.issues || [];
    if (issues.length) {
      const heading = DRAUtil.makeElement("p","Potential issues detected:","subtle");
      const list = DRAUtil.makeElement("ul",undefined,"issue-list");
      issues.forEach(issue => list.append(DRAUtil.makeElement("li",issue)));
      container.append(heading,list);
    } else {
      container.append(DRAUtil.makeElement("p","No obvious quality issues detected by the heuristic checks.","good-note"));
    }
  }
  function renderOperations(container, operations) {
    container.replaceChildren();
    const applied = operations?.applied || [], skipped = operations?.skipped || [];
    if (!applied.length) container.append(DRAUtil.makeElement("p","No corrections were applied by the current rules.","good-note"));
    if (applied.length) {
      container.append(DRAUtil.makeElement("p","Applied","subtle"));
      const list = DRAUtil.makeElement("ul",undefined,"operation-list");
      applied.forEach(op => list.append(DRAUtil.makeElement("li",`${op.name}: ${op.reason || ""}`)));
      container.append(list);
    }
    if (skipped.length) {
      container.append(DRAUtil.makeElement("p","Skipped","subtle"));
      const list = DRAUtil.makeElement("ul",undefined,"operation-list");
      skipped.forEach(op => list.append(DRAUtil.makeElement("li",`${op.name}: ${op.reason || ""}`)));
      container.append(list);
    }
  }
  function showEnhancedVariant() {
    if (!currentDocument) return;
    const imageUrl = isBoldApplied && boldImageUrl ? boldImageUrl : currentDocument.urls.enhanced;
    setImage("enhanced-image","enhanced-unavailable",imageUrl);
    $("enhanced-tag").textContent = isBoldApplied ? "Bold text applied" : "Enhanced";
    $("bold-image-button").textContent = isBoldApplied ? "Use standard image" : "Bold text";
    $("bold-image-button").setAttribute("aria-pressed",String(isBoldApplied));
    $("download-enhanced").onclick = event => {
      event.preventDefault();
      const downloadUrlValue = isBoldApplied ? `${boldImageUrl}?download=1` : `${currentDocument.urls.enhanced}?download=1`;
      const filename = isBoldApplied ? "restored-document-bold.png" : "restored-document.png";
      downloadUrl(downloadUrlValue,filename);
    };
  }
  function showDocument(doc) {
    currentDocument = doc;
    boldImageUrl = null;
    isBoldApplied = false;
    results.classList.remove("hidden");
    setImage("original-image","original-unavailable",doc.urls.original);
    showEnhancedVariant();
    $("download-original").onclick = (event) => { event.preventDefault(); downloadUrl(doc.urls.original + "?download=1", `original-${doc.filename || "document"}`); };
    $("bold-image-button").disabled = false;
    renderQuality($("quality-content"),doc.quality_before,doc.quality_after);
    renderOperations($("operations-content"),doc.operations);
    $("ocr-button").disabled = false;
    results.scrollIntoView({behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth",block:"start"});
  }

  fileInput.addEventListener("change", () => setChosenFile(fileInput.files[0]));
  $("remove-file").addEventListener("click", clearChosen);
  dropZone.addEventListener("dragover", e => {e.preventDefault();dropZone.classList.add("dragging");});
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragging"));
  dropZone.addEventListener("drop", e => {e.preventDefault();dropZone.classList.remove("dragging");setChosenFile(e.dataTransfer.files[0]);});
  restoreButton.addEventListener("click", async () => {
    if (!chosenFile || isBusy) return;
    setBusy(true); DRAUtil.showMessage(uploadMessage,"Uploading, analyzing, and restoring your document…","info");
    try {
      const doc = await DRAApi.upload(chosenFile);
      DRAUtil.showMessage(uploadMessage,"Document restored successfully.","success");
      showDocument(doc);
    } catch (error) { DRAUtil.showMessage(uploadMessage,error.message,"error"); }
    finally { setBusy(false); }
  });
  $("bold-image-button").addEventListener("click", async () => {
    if (!currentDocument || isBusy) return;
    DRAUtil.clearMessage($("bold-image-message"));
    if (isBoldApplied) {
      isBoldApplied = false;
      showEnhancedVariant();
      DRAUtil.showMessage($("bold-image-message"),"Standard restored image selected.","info");
      return;
    }
    if (boldImageUrl) {
      isBoldApplied = true;
      showEnhancedVariant();
      DRAUtil.showMessage($("bold-image-message"),"Text-boldened image selected. The download now includes the stronger text.","success");
      return;
    }
    setBusy(true);
    DRAUtil.showMessage($("bold-image-message"),"Applying image-based text boldening…","info");
    try {
      const variant = await DRAApi.bold(currentDocument.id);
      if (!variant?.url) throw new Error("The bold image was not returned by the server.");
      boldImageUrl = variant.url;
      isBoldApplied = true;
      showEnhancedVariant();
      DRAUtil.showMessage($("bold-image-message"),"Text was strengthened in the restored image. Download restored image to save this version.","success");
    } catch (error) {
      DRAUtil.showMessage($("bold-image-message"),error.message,"error");
    } finally { setBusy(false); }
  });
  $("ocr-button").addEventListener("click", async () => {
    if (!currentDocument || isBusy) return;
    setBusy(true); DRAUtil.showMessage(ocrMessage,"Extracting text. First-time model loading may take a while…","info");
    $("text-result").classList.add("hidden");
    const language = $("language-select").value;
    try {
      const result = await DRAApi.ocr(currentDocument.id,language,$("ocr-source").value);
      extractedText.textContent = result?.text || "";
      extractedText.lang = language === "tamil" ? "ta" : "en";
      $("download-text").onclick = event => {
        event.preventDefault();
        const blob = new Blob([extractedPlainText()], {type:"text/plain;charset=utf-8"});
        const url = URL.createObjectURL(blob), link = document.createElement("a");
        link.href = url; link.download = `document-${language}.txt`; link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      };
      if (result?.text && result.text.trim()) {
        $("text-result").classList.remove("hidden");
        $("copy-text").disabled = false;
        $("download-text").classList.remove("disabled");
        $("download-text").setAttribute("aria-disabled", "false");
        DRAUtil.showMessage(ocrMessage,"Text extraction completed.","success");
      } else {
        $("text-result").classList.remove("hidden");
        $("copy-text").disabled = true;
        $("download-text").classList.add("disabled");
        $("download-text").setAttribute("aria-disabled", "true");
        DRAUtil.showMessage(ocrMessage,"No text was detected. Try the original image or a clearer scan.","info");
      }
    } catch(error) { DRAUtil.showMessage(ocrMessage,error.message,"error"); }
    finally { setBusy(false); }
  });
  $("copy-text").addEventListener("click", async () => {
    const text = extractedPlainText();
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard access is unavailable.");
      await navigator.clipboard.writeText(text);
      $("copy-text").textContent = "Copied";
      setTimeout(() => $("copy-text").textContent = "Copy text",1200);
    } catch (_error) {
      const range = document.createRange(); range.selectNodeContents(extractedText);
      const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range);
      DRAUtil.showMessage(ocrMessage,"Clipboard access was blocked. The text is selected; copy it manually.","info");
    }
  });
  $("reset-button").addEventListener("click", () => {
    currentDocument = null; clearChosen(); results.classList.add("hidden");
    DRAUtil.clearMessage(uploadMessage); DRAUtil.clearMessage(ocrMessage);
    DRAUtil.clearMessage($("bold-image-message"));
    $("quality-content").replaceChildren(); $("operations-content").replaceChildren();
    extractedText.textContent = ""; $("text-result").classList.add("hidden");
    $("copy-text").disabled = true; $("download-text").classList.add("disabled"); $("download-text").setAttribute("aria-disabled", "true");
    ["original-image","enhanced-image"].forEach(id => {$(id).removeAttribute("src");$(id).classList.remove("hidden");});
    $("ocr-button").disabled = true;
    $("bold-image-button").disabled = true; $("bold-image-button").textContent = "Bold text";
    $("bold-image-button").setAttribute("aria-pressed","false");
    $("enhanced-tag").textContent = "Enhanced";
    boldImageUrl = null; isBoldApplied = false;
    window.scrollTo({top:0,behavior:"auto"});
  });
  $("language-select").addEventListener("change", () => updateModelHint());

  let languageStatus = {};
  function updateModelHint() {
    const language = $("language-select").value, info = languageStatus[language];
    $("model-status").textContent = info ? info.message : "OCR model status could not be determined.";
  }
  DRAApi.languages().then(languages => {
    languageStatus = Object.fromEntries(languages.map(item => [item.id,item]));
    updateModelHint();
  }).catch(() => {$("model-status").textContent = "Could not check OCR model availability. The app can still restore images.";});
  $("ocr-button").disabled = true;
})();
