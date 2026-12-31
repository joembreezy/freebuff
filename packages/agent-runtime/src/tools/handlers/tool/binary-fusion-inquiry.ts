import path from 'path'

import { jsonToolResult } from '@codebuff/common/util/messages'

import type { CodebuffToolHandlerFunction } from '../handler-function-type'
import type {
  CodebuffToolCall,
  CodebuffToolOutput,
} from '@codebuff/common/tools/list'
import type { ProjectFileContext } from '@codebuff/common/util/file'

type ToolName = 'binary_fusion_inquiry'

/**
 * Sends the tool input as JSON to binary-fusion/bf_e001_cli.py on stdin and
 * returns the wrapper's JSON output. The engine reads BF_E001_* env vars from
 * the server process environment.
 */
export const handleBinaryFusionInquiry = (async (params: {
  previousToolCallFinished: Promise<void>
  toolCall: CodebuffToolCall<ToolName>
  fileContext: ProjectFileContext
}): Promise<{ output: CodebuffToolOutput<ToolName> }> => {
  const { previousToolCallFinished, toolCall, fileContext } = params
  await previousToolCallFinished

  const projectRoot = fileContext.projectRoot
  if (!projectRoot) {
    return {
      output: jsonToolResult({
        ok: false,
        error: 'binary_fusion_inquiry needs a project root to find the engine',
      }),
    }
  }

  const scriptPath = path.join(
    projectRoot,
    'binary-fusion',
    'bf_e001_cli.py',
  )
  const python = process.env.BF_E001_PYTHON || 'python3'

  let proc: ReturnType<typeof Bun.spawn>
  try {
    proc = Bun.spawn([python, scriptPath], {
      cwd: projectRoot,
      stdin: 'pipe',
      stdout: 'pipe',
      stderr: 'pipe',
      env: { ...process.env },
    })
  } catch (error) {
    return {
      output: jsonToolResult({
        ok: false,
        error: `could not start ${python}: ${error instanceof Error ? error.message : String(error)}`,
      }),
    }
  }

  try {
    proc.stdin.write(JSON.stringify(toolCall.input))
    await proc.stdin.end()
  } catch {
    // The process may exit before reading all input; the exit code reports it.
  }

  const [stdout, stderr, exitCode] = await Promise.all([
    new Response(proc.stdout).text(),
    new Response(proc.stderr).text(),
    proc.exited,
  ])

  if (exitCode !== 0) {
    return {
      output: jsonToolResult({
        ok: false,
        error: `BF-E001 engine exited with code ${exitCode}: ${stderr.trim().slice(0, 500)}`,
      }),
    }
  }

  try {
    const parsed = JSON.parse(stdout)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return { output: jsonToolResult(parsed) }
    }
    return {
      output: jsonToolResult({
        ok: false,
        error: 'BF-E001 engine returned JSON that is not an object',
      }),
    }
  } catch {
    return {
      output: jsonToolResult({
        ok: false,
        error: `BF-E001 engine returned non-JSON: ${stdout.trim().slice(0, 500)}`,
      }),
    }
  }
}) satisfies CodebuffToolHandlerFunction<ToolName>
