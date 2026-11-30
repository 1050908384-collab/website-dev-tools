// Loaded after the generated `input` binding. Uses only official ego-browser helpers.
const fs = await import('node:fs/promises');
const entry = input.spaceId === null || input.spaceId === undefined
  ? undefined : (await listTaskSpaces()).find(s => s.id === input.spaceId);
if (input.spaceId !== null && input.spaceId !== undefined && !entry) {
  throw new Error('The requested task space no longer exists; inspect task state before continuing');
}
const task = !entry ? await taskSpace(input.goal)
  : entry.ownership === 'user' ? await claimTaskSpace(input.spaceId)
  : entry.ownership === 'agentDelegatedToUser' ? await takeOverTaskSpace(input.spaceId)
  : await taskSpace(input.spaceId);
console.log({ taskSpaceId: task.spaceId });
const page = (await task.pages())[0] ?? await task.adopt((await task.tabs())[0].page);
const report = {
  schema_version: 1, tool: 'project-check', version: input.version, kind: 'browser',
  project_id: input.projectId, config_sha256: input.configSha256,
  task_space_id: task.spaceId, started_at: new Date().toISOString(), status: 'running', checks: [],
};
await fs.writeFile(input.reportPath, JSON.stringify(report, null, 2), 'utf8');
await page.cdp('Page.addScriptToEvaluateOnNewDocument', { source: `
  window.__deliveryErrors = [];
  addEventListener('error', event => {
    const message = event.message || ('Resource failed: ' + (event.target?.tagName || 'unknown'));
    window.__deliveryErrors.push(String(message).slice(0, 500));
  }, true);
  addEventListener('unhandledrejection', event => {
    window.__deliveryErrors.push(String(event.reason?.message || event.reason || 'Unhandled rejection').slice(0, 500));
  });
` });
try {
  for (const viewport of input.settings.viewports) {
    if (!(viewport.width > 0 && viewport.height > 0)) throw new Error('Invalid viewport');
    for (const path of input.settings.paths) {
      const url = new URL(path, input.settings.base_url).href;
      await page.goto(url);
      // Navigation and per-origin zoom/DPI can change effective CSS dimensions.
      // Calibrate against the page's observed size, not just the requested CDP size.
      let width = viewport.width, height = viewport.height;
      for (let attempt = 0; attempt < 3; attempt++) {
        await page.cdp('Emulation.setDeviceMetricsOverride', {
          width, height, deviceScaleFactor: 1, mobile: false,
        });
        const actual = await page.evaluate(() => ({ width: innerWidth, height: innerHeight }));
        if (Math.abs(actual.width - viewport.width) <= 1 && Math.abs(actual.height - viewport.height) <= 1) break;
        width = Math.max(1, Math.round(width * viewport.width / actual.width));
        height = Math.max(1, Math.round(height * viewport.height / actual.height));
      }
      if (input.settings.ready_selector) await page.waitForSelector(input.settings.ready_selector, { state: 'visible' });
      for (const step of input.settings.steps || []) {
        if (step.type === 'click') await page.click(step.selector, { label: step.label || 'run project scenario action' });
        else if (step.type === 'fill') await page.fill(step.selector, step.value);
        else if (step.type === 'wait') await page.waitForSelector(step.selector, { state: 'visible' });
        else if (step.type === 'expect_text') {
          await page.waitForFunction(text => document.body.innerText.includes(text), step.text, { timeout: step.timeout_ms || 10000 });
        } else throw new Error('Unsupported browser step: ' + step.type);
      }
      const observed = await page.evaluate(expected => ({
        url: location.href, title: document.title,
        actual_viewport: { width: innerWidth, height: innerHeight },
        overflow: document.documentElement.scrollWidth > innerWidth + 1,
        errors: window.__deliveryErrors || [],
        missing_text: expected.filter(text => !document.body.innerText.includes(text)),
      }), input.settings.expected_text || []);
      const viewportMatches = Math.abs(observed.actual_viewport.width - viewport.width) <= 1 && Math.abs(observed.actual_viewport.height - viewport.height) <= 1;
      const passed = viewportMatches && !observed.overflow && !observed.errors.length && !observed.missing_text.length;
      report.checks.push({ requested_url: url, viewport, status: passed ? 'passed' : 'failed', ...observed });
      await fs.writeFile(input.reportPath, JSON.stringify(report, null, 2), 'utf8');
    }
  }
  report.status = report.checks.every(check => check.status === 'passed') ? 'passed' : 'failed';
  // A DOM observation alone does not prove the HTTP status or all business behavior.
  report.coverage = ['configured visible text', 'observed CSS viewport sizes', 'horizontal overflow', 'observed JS and resource errors', 'configured scenario steps'];
  report.limitations = ['Responsive CSS viewport checks use desktop input and user agent; no claim of native mobile device or touch emulation'];
  console.log(await page.snapshot());
} catch (error) {
  report.status = 'interrupted';
  report.error = String(error.message || error);
  throw error;
} finally {
  report.completed_at = new Date().toISOString();
  await fs.writeFile(input.reportPath, JSON.stringify(report, null, 2), 'utf8');
  console.log({ status: report.status, report: input.reportPath, taskSpaceId: task.spaceId });
}
// Caller inspects results; task.finish() belongs in a separate final round.
