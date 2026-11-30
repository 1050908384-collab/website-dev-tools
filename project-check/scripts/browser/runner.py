"""Generate UTF-8 task scripts for the official ego-browser Node.js entry point."""
from pathlib import Path
import json
import shutil

from contracts import VERSION, emit, execute, load_config, new_run, now, read_json, write_json


def invoke(script, log):
    executable = shutil.which('ego-browser') or shutil.which('ego-browser.exe')
    if not executable:
        raise ValueError('ego-browser is not on PATH; follow the installed ego-browser skill')
    uri = script.resolve().as_uri()
    return execute([executable, 'nodejs', '-e', "await import('" + uri + "')"], script.parent, 300, log)


def browser_command(args):
    if args.operation == 'browser-finish':
        report_path = Path(args.report).resolve()
        report = read_json(report_path)
        if report.get('tool') != 'project-check' or report.get('kind') != 'browser' or not report.get('task_space_id'):
            raise ValueError('Not a completed browser observation report with a task space')
        if report.get('status') not in {'passed', 'failed'} or not report.get('completed_at'):
            raise ValueError('Browser work stopped for an error/control event; inspect and resolve it in the same space before finishing')
        script = report_path.parent / 'round-finish.mjs'
        if script.exists():
            raise ValueError('This report already has a finish round; inspect its log before retrying')
        script.write_text(f"const task = await taskSpace({int(report['task_space_id'])});\nawait task.finish({{ keep: [] }});\n", encoding='utf-8')
        result = invoke(script, report_path.parent / 'finish.log')
        emit(result)
        return 0 if result['status'] == 'passed' else 1
    config, project, config_sha = load_config(args.config)
    settings = config.get('check', {}).get('browser', {})
    if not isinstance(settings.get('base_url'), str) or not settings['base_url'].startswith(('http://', 'https://')):
        raise ValueError('Set check.browser.base_url to the actual running site URL')
    if settings.get('steps') and not args.allow_actions:
        raise ValueError('Scenario actions require --allow-actions after confirming they belong to the requested task')
    if not settings.get('paths') or not settings.get('viewports'):
        raise ValueError('Browser paths and viewports must be non-empty')
    run = new_run('browser')
    report = run / 'report.json'
    data = {'settings': settings, 'spaceId': args.space_id, 'reportPath': str(report),
            'projectId': config['project_id'], 'configSha256': config_sha, 'version': VERSION,
            'goal': f"{config['project_id']} browser check {run.name}"}
    template = (Path(__file__).parent / 'check.mjs').read_text(encoding='utf-8')
    script = run / 'round-01.mjs'
    script.write_text('const input = ' + json.dumps(data, ensure_ascii=False) + ';\n' + template, encoding='utf-8')
    result = invoke(script, run / 'ego.log')
    if report.exists():
        observed = read_json(report)
        write_json(report, observed)
        emit({'status': observed['status'], 'report': str(report), 'task_space_id': observed.get('task_space_id'),
              'next': 'Inspect results; finish completed browser work in a separate round. On interruption inspect/control-handoff in the same space first.'})
        return 0 if result['status'] == 'passed' and observed['status'] == 'passed' else 1
    emit({'status': 'unknown', 'log': str(run / 'ego.log'),
          'message': 'Inspect the ego log and current task space; do not create a replacement space to bypass an error or user control'})
    return 1
