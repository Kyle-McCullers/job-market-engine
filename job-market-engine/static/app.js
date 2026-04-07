async function apiFetch(url, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const resp = await fetch(url, opts);
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ error: resp.statusText }));
    throw new Error(err.error || resp.statusText);
  }
  return resp.json();
}

function setCellEditable(cell, onSave) {
  cell.contentEditable = 'true';
  cell.focus();
  cell.addEventListener('blur', async () => {
    cell.contentEditable = 'false';
    await onSave(cell.textContent.trim());
  }, { once: true });
}
