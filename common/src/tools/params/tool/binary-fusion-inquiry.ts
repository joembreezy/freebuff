import z from 'zod/v4'

import { $getNativeToolCallExampleString, jsonToolResultSchema } from '../utils'

import type { $ToolParams } from '../../constants'

const toolName = 'binary_fusion_inquiry'
const endsAgentStep = false

const inputSchema = z
  .object({
    definition_key: z
      .string()
      .min(1, 'definition_key cannot be empty')
      .max(128, 'definition_key must be 128 characters or fewer')
      .describe(
        'Stable identifier for this inquiry definition. The model answer must repeat it exactly.',
      ),
    question: z
      .string()
      .min(1, 'question cannot be empty')
      .describe('The question to answer from the inputs.'),
    inputs: z
      .array(
        z
          .object({
            input_id: z
              .string()
              .min(1, 'input_id cannot be empty')
              .describe('Unique id for this input within the inquiry.'),
            source: z
              .string()
              .min(1, 'source cannot be empty')
              .describe('Where this input comes from.'),
            content: z
              .string()
              .min(1, 'content cannot be empty')
              .describe('The claim or text this input makes.'),
            evidence: z
              .array(z.string().min(1))
              .default([])
              .describe('Supporting evidence lines for this input. May be empty.'),
          })
          .strict(),
      )
      .min(2, 'At least two inputs are required')
      .describe(
        'Two or more inputs to compare. Use inputs that disagree, or where one side has missing evidence.',
      ),
  })
  .strict()

export const binaryFusionIssueSchema = z
  .object({
    issue_id: z.string(),
    kind: z.enum(['contradiction', 'missing_evidence', 'gap']),
    input_ids: z.array(z.string()),
    material: z.boolean(),
    description: z.string(),
  })
  .strict()

export const binaryFusionVerdictSchema = z
  .object({
    definition_key: z.string(),
    valid: z.boolean(),
    status: z.enum(['resolved', 'unresolved', 'invalid']),
    issues: z.array(binaryFusionIssueSchema),
    recursion: z
      .object({
        decision: z.boolean(),
        next_inquiry: z.string(),
      })
      .strict(),
    errors: z.array(z.string()),
    model_raw_answer: z.string(),
    elapsed_ms: z.number(),
  })
  .strict()

export const binaryFusionResultSchema = z.union([
  z
    .object({
      ok: z.literal(true),
      verdict: binaryFusionVerdictSchema,
    })
    .strict(),
  z
    .object({
      ok: z.literal(false),
      error: z.string(),
    })
    .strict(),
])

const description = `
Run one Binary Fusion BF-E001 inquiry over two or more inputs.

Use when:
- Two inputs disagree, or one side has missing evidence.
- You need a recorded verdict: status, issues, recursion decision, and validity.

The engine asks the configured local model for strict JSON, rejects malformed
answers, and recurses only when the state is unresolved, a material issue is
open, and next_inquiry is non-blank. Report the verdict to the user. Do not
start a new inquiry unless the verdict's recursion decision is true.

Examples:
${$getNativeToolCallExampleString({
  toolName,
  inputSchema,
  input: {
    definition_key: 'release-build-trigger',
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
  },
})}
`.trim()

export const binaryFusionInquiryParams = {
  toolName,
  endsAgentStep,
  description,
  inputSchema,
  outputSchema: jsonToolResultSchema(binaryFusionResultSchema),
} satisfies $ToolParams
