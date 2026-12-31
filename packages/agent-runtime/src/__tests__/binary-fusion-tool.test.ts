import path from 'path'

import { afterEach, describe, expect, test } from 'bun:test'

import { handleBinaryFusionInquiry } from '../tools/handlers/tool/binary-fusion-inquiry'

import type { ProjectFileContext } from '@codebuff/common/util/file'

const repoRoot = path.resolve(import.meta.dir, '../../../..')

function validAnswer(definitionKey: string) {
  return {
    definition_key: definitionKey,
    status: 'unresolved',
    issues: [
      {
        issue_id: 'issue-1',
        kind: 'contradiction',
        input_ids: ['ci-config', 'release-notes'],
        material: true,
        description: 'The two sources disagree about the trigger.',
      },
    ],
    next_inquiry: 'Ask the release team which trigger is current.',
  }
}

function inputFor(definitionKey: string) {
  return {
    definition_key: definitionKey,
    question: 'Does the build run on every commit?',
    inputs: [
      {
        input_id: 'ci-config',
        source: 'ci-pipeline.yml',
        content: 'The build runs on every commit.',
        evidence: ['ci-pipeline.yml line 12: on: [push]'],
      },
      {
        input_id: 'release-notes',
        source: 'release runbook',
        content: 'The build runs only for release tags.',
        evidence: ['release-runbook.md: build triggered by tag v*'],
      },
    ],
  }
}

function makeToolCall(input: unknown) {
  return {
    toolName: 'binary_fusion_inquiry' as const,
    toolCallId: 'bf-call-1',
    input,
  } as any
}

function projectContext(projectRoot: string) {
  return { projectRoot } as ProjectFileContext
}

let server: ReturnType<typeof Bun.serve> | undefined
let previousBaseUrl: string | undefined

function startModelServer(answer: unknown) {
  const content = typeof answer === 'string' ? answer : JSON.stringify(answer)
  server = Bun.serve({
    port: 0,
    fetch: async () => {
      return Response.json({
        id: 'mock',
        choices: [
          { index: 0, message: { role: 'assistant', content }, finish_reason: 'stop' },
        ],
      })
    },
  })
  previousBaseUrl = process.env.BF_E001_MODEL_BASE_URL
  process.env.BF_E001_MODEL_BASE_URL = `http://127.0.0.1:${server.port}/v1`
  return server
}

afterEach(() => {
  server?.stop(true)
  server = undefined
  if (previousBaseUrl === undefined) {
    delete process.env.BF_E001_MODEL_BASE_URL
  } else {
    process.env.BF_E001_MODEL_BASE_URL = previousBaseUrl
  }
})

describe('binary_fusion_inquiry tool', () => {
  test('passes the input to the BF-E001 engine and returns the verdict', async () => {
    startModelServer(validAnswer('release-build-trigger'))

    const { output } = await handleBinaryFusionInquiry({
      previousToolCallFinished: Promise.resolve(),
      toolCall: makeToolCall(inputFor('release-build-trigger')),
      fileContext: projectContext(repoRoot),
    })

    const result = (output[0] as { type: 'json'; value: any }).value
    expect(result.ok).toBe(true)
    expect(result.verdict.valid).toBe(true)
    expect(result.verdict.status).toBe('unresolved')
    expect(result.verdict.issues).toHaveLength(1)
    expect(result.verdict.recursion.decision).toBe(true)
    expect(result.verdict.recursion.next_inquiry).toContain('release team')
    expect(result.verdict.definition_key).toBe('release-build-trigger')
  })

  test('rejects a malformed model answer', async () => {
    startModelServer('this is not json')

    const { output } = await handleBinaryFusionInquiry({
      previousToolCallFinished: Promise.resolve(),
      toolCall: makeToolCall(inputFor('release-build-trigger')),
      fileContext: projectContext(repoRoot),
    })

    const result = (output[0] as { type: 'json'; value: any }).value
    expect(result.ok).toBe(true)
    expect(result.verdict.valid).toBe(false)
    expect(result.verdict.status).toBe('invalid')
    expect(result.verdict.recursion.decision).toBe(false)
    expect(result.verdict.errors.length).toBeGreaterThan(0)
  })

  test('rejects a definition_key mismatch', async () => {
    startModelServer(validAnswer('wrong-key'))

    const { output } = await handleBinaryFusionInquiry({
      previousToolCallFinished: Promise.resolve(),
      toolCall: makeToolCall(inputFor('release-build-trigger')),
      fileContext: projectContext(repoRoot),
    })

    const result = (output[0] as { type: 'json'; value: any }).value
    expect(result.ok).toBe(true)
    expect(result.verdict.valid).toBe(false)
    expect(
      result.verdict.errors.some((e: string) => e.includes('definition_key')),
    ).toBe(true)
  })

  test('reports a missing engine script as an error result', async () => {
    const { output } = await handleBinaryFusionInquiry({
      previousToolCallFinished: Promise.resolve(),
      toolCall: makeToolCall(inputFor('release-build-trigger')),
      fileContext: projectContext('/tmp/bf-e001-missing-project'),
    })

    const result = (output[0] as { type: 'json'; value: any }).value
    expect(result.ok).toBe(false)
    expect(typeof result.error).toBe('string')
  })
})
