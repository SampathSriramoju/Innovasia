package com.bolkisan.farmer.presentation.common

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// High-contrast, sunlight-resistant palette for rural outdoor environments
private val SunlightHighContrastText = Color(0xFF0F172A) // Slate-900 (>14:1 contrast on white)
private val ActionPointGreen = Color(0xFF14532D) // Deep Forest Green
private val StepBadgeBackground = Color(0xFF14532D)
private val StepBadgeText = Color(0xFFFFFFFF)

private sealed class AdvisoryBlock {
    data class NumberedStep(val stepNumber: String, val content: String) : AdvisoryBlock()
    data class BulletPoint(val content: String) : AdvisoryBlock()
    data class KeyActionBox(val label: String, val content: String) : AdvisoryBlock()
    data class Paragraph(val content: String) : AdvisoryBlock()
}

/**
 * Premium Agricultural AI Advisory Text Renderer.
 * Specially calibrated for Indian rural farmers reading screens under direct sunlight:
 * - High-contrast charcoal/slate typography (>14:1 contrast on white/cream backgrounds)
 * - Numbered steps with prominent badge indicators and 10dp vertical spacing
 * - Bold highlighted action points (dosage, chemical, timings)
 * - Proper line-height and enlarged text size (15.5sp - 16sp)
 */
@Composable
fun FarmerFormattedAdvisoryText(
    text: String,
    modifier: Modifier = Modifier,
    baseFontSize: TextUnit = 15.5.sp,
    contrastColor: Color = SunlightHighContrastText
) {
    val blocks = remember(text) { parseAdvisoryBlocks(text) }

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        blocks.forEach { block ->
            when (block) {
                is AdvisoryBlock.NumberedStep -> {
                    NumberedStepItem(
                        stepNumber = block.stepNumber,
                        content = block.content,
                        baseFontSize = baseFontSize,
                        textColor = contrastColor
                    )
                }
                is AdvisoryBlock.BulletPoint -> {
                    BulletPointItem(
                        content = block.content,
                        baseFontSize = baseFontSize,
                        textColor = contrastColor
                    )
                }
                is AdvisoryBlock.KeyActionBox -> {
                    KeyActionBoxItem(
                        label = block.label,
                        content = block.content,
                        baseFontSize = baseFontSize,
                        textColor = contrastColor
                    )
                }
                is AdvisoryBlock.Paragraph -> {
                    Text(
                        text = formatInlineActionPoints(block.content, textColor = contrastColor),
                        fontSize = baseFontSize,
                        lineHeight = (baseFontSize.value * 1.5f).sp,
                        color = contrastColor,
                        fontWeight = FontWeight.Medium
                    )
                }
            }
        }
    }
}

@Composable
private fun NumberedStepItem(
    stepNumber: String,
    content: String,
    baseFontSize: TextUnit,
    textColor: Color
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 3.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top
    ) {
        // High-contrast Step Badge
        Box(
            modifier = Modifier
                .padding(top = 2.dp)
                .size(24.dp)
                .clip(CircleShape)
                .background(StepBadgeBackground),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = stepNumber,
                color = StepBadgeText,
                fontSize = 12.sp,
                fontWeight = FontWeight.ExtraBold
            )
        }

        // Formatted Step Text with bold action points
        Text(
            text = formatInlineActionPoints(content, textColor = textColor),
            fontSize = baseFontSize,
            lineHeight = (baseFontSize.value * 1.5f).sp,
            color = textColor,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.weight(1f)
        )
    }
}

@Composable
private fun BulletPointItem(
    content: String,
    baseFontSize: TextUnit,
    textColor: Color
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 2.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top
    ) {
        Box(
            modifier = Modifier
                .padding(top = 7.dp)
                .size(7.dp)
                .clip(CircleShape)
                .background(ActionPointGreen)
        )

        Text(
            text = formatInlineActionPoints(content, textColor = textColor),
            fontSize = baseFontSize,
            lineHeight = (baseFontSize.value * 1.45f).sp,
            color = textColor,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.weight(1f)
        )
    }
}

@Composable
private fun KeyActionBoxItem(
    label: String,
    content: String,
    baseFontSize: TextUnit,
    textColor: Color
) {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(Color(0xFFF0FDF4))
            .border(1.dp, Color(0xFFBBF7D0), RoundedCornerShape(8.dp))
            .padding(horizontal = 12.dp, vertical = 8.dp)
    ) {
        Column {
            Text(
                text = label.uppercase(),
                fontSize = 11.5.sp,
                fontWeight = FontWeight.ExtraBold,
                color = ActionPointGreen
            )
            Spacer(modifier = Modifier.height(3.dp))
            Text(
                text = formatInlineActionPoints(content, textColor = textColor),
                fontSize = baseFontSize,
                lineHeight = (baseFontSize.value * 1.45f).sp,
                color = textColor,
                fontWeight = FontWeight.SemiBold
            )
        }
    }
}

/**
 * Parses markdown bold (**text**) and key dosage/action phrases into AnnotatedString with high contrast.
 */
private fun formatInlineActionPoints(
    rawText: String,
    textColor: Color
) = buildAnnotatedString {
    val clean = rawText.trim()
    val parts = clean.split("**")

    for (i in parts.indices) {
        val part = parts[i]
        if (i % 2 == 1) {
            // Bold Action Point
            withStyle(
                SpanStyle(
                    fontWeight = FontWeight.ExtraBold,
                    color = ActionPointGreen
                )
            ) {
                append(part)
            }
        } else {
            // Check for key action keywords like "Dosage:", "మోతాదు:", "నివారణ:", "Warning:"
            val colonIndex = part.indexOf(':')
            if (colonIndex in 1..25 && !part.take(colonIndex).contains("\n")) {
                val prefix = part.substring(0, colonIndex + 1)
                val rest = part.substring(colonIndex + 1)
                withStyle(
                    SpanStyle(
                        fontWeight = FontWeight.ExtraBold,
                        color = ActionPointGreen
                    )
                ) {
                    append(prefix)
                }
                withStyle(
                    SpanStyle(
                        fontWeight = FontWeight.Medium,
                        color = textColor
                    )
                ) {
                    append(rest)
                }
            } else {
                withStyle(
                    SpanStyle(
                        fontWeight = FontWeight.Medium,
                        color = textColor
                    )
                ) {
                    append(part)
                }
            }
        }
    }
}

/**
 * Splits raw advice into structured blocks (Numbered steps, bullets, action boxes, paragraphs).
 */
private fun parseAdvisoryBlocks(text: String): List<AdvisoryBlock> {
    if (text.isBlank()) return emptyList()

    val lines = text.lines()
    val blocks = mutableListOf<AdvisoryBlock>()
    var currentParagraph = StringBuilder()

    fun flushParagraph() {
        if (currentParagraph.isNotBlank()) {
            blocks.add(AdvisoryBlock.Paragraph(currentParagraph.toString().trim()))
            currentParagraph = StringBuilder()
        }
    }

    val stepRegex = Regex("""^(?:(?:\*\*)?(?:Step|దశ|चरण)\s*(\d+)[\.:]?|(\d+)[\.\):\-]|\((\d+)\))\s*(.*)$""", RegexOption.IGNORE_CASE)
    val bulletRegex = Regex("""^[\*\-•▪]\s*(.*)$""")
    val actionBoxRegex = Regex("""^(?:\[Verified:\s*([^\]]+)\]|\*\*(Important|హెచ్చరిక|గమనిక|Dosage|మోతాదు|Action|సూచన)\*\*:\s*(.*))$""", RegexOption.IGNORE_CASE)

    for (line in lines) {
        val trimmed = line.trim()
        if (trimmed.isBlank()) {
            flushParagraph()
            continue
        }

        // Check if Action Box
        val actionBoxMatch = actionBoxRegex.find(trimmed)
        if (actionBoxMatch != null) {
            flushParagraph()
            val label = actionBoxMatch.groupValues[1].ifBlank { actionBoxMatch.groupValues[2] }
            val content = actionBoxMatch.groupValues[3].ifBlank { trimmed }
            blocks.add(AdvisoryBlock.KeyActionBox(label = label, content = content))
            continue
        }

        // Check if Numbered Step
        val stepMatch = stepRegex.find(trimmed)
        if (stepMatch != null) {
            flushParagraph()
            val stepNum = stepMatch.groupValues[1]
                .ifBlank { stepMatch.groupValues[2] }
                .ifBlank { stepMatch.groupValues[3] }
            val stepContent = stepMatch.groupValues[4]
            blocks.add(AdvisoryBlock.NumberedStep(stepNumber = stepNum, content = stepContent))
            continue
        }

        // Check if Bullet Point
        val bulletMatch = bulletRegex.find(trimmed)
        if (bulletMatch != null) {
            flushParagraph()
            blocks.add(AdvisoryBlock.BulletPoint(content = bulletMatch.groupValues[1]))
            continue
        }

        // Regular sentence or paragraph line
        if (currentParagraph.isNotEmpty()) {
            currentParagraph.append(" ")
        }
        currentParagraph.append(trimmed)
    }

    flushParagraph()
    return blocks
}
