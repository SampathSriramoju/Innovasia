package com.bolkisan.farmer.presentation.common

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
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
private val WarningBoxBg = Color(0xFFFFFBEB)
private val WarningBoxBorder = Color(0xFFFDE68A)
private val WarningBoxAccent = Color(0xFFB45309)

sealed class AdvisoryBlock {
    data class Heading(val level: Int, val title: String) : AdvisoryBlock()
    data class NumberedStep(val stepNumber: String, val content: String) : AdvisoryBlock()
    data class BulletPoint(val content: String) : AdvisoryBlock()
    data class KeyActionBox(val label: String, val content: String, val isWarning: Boolean = false) : AdvisoryBlock()
    data class Table(val headers: List<String>, val rows: List<List<String>>) : AdvisoryBlock()
    data class Paragraph(val content: String) : AdvisoryBlock()
}

/**
 * Deduplicates citations while preserving order and removing blank or near-duplicate entries.
 */
fun deduplicateCitations(citations: List<String>): List<String> {
    if (citations.isEmpty()) return emptyList()
    val seen = LinkedHashSet<String>()
    val result = mutableListOf<String>()
    for (raw in citations) {
        val cleaned = raw.trim().replace(Regex("""\s+"""), " ")
        if (cleaned.isBlank()) continue
        val normKey = cleaned.lowercase()
        if (seen.add(normKey)) {
            result.add(cleaned)
        }
    }
    return result
}

/**
 * Splits inline concatenated numbered steps (e.g. "1. Test soil... 2. Add manure... 3. Grow green manure...")
 * onto separate lines without breaking decimal numbers like "1.5 ml/L".
 */
internal fun splitInlineNumberedSteps(rawText: String): String {
    if (rawText.isBlank()) return rawText
    // Match whitespace (or sentence-ending punctuation + space) followed by 1-2 digits, a dot, space(s), and a letter
    val inlineStepRegex = Regex("""(?<=[\s\.\!\?\:\;])(\d{1,2})\.\s+(?=[\p{L}\(\[])""")
    return rawText.lines().joinToString("\n") { line ->
        val trimmed = line.trim()
        if (trimmed.startsWith("|")) {
            trimmed
        } else {
            inlineStepRegex.replace(trimmed) { m ->
                "\n${m.groupValues[1]}. "
            }
        }
    }
}

/**
 * Premium Agricultural AI Advisory Text Renderer.
 * Supports Markdown headings, bold, inline code, numbered steps, bullets, callout boxes, and tables.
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
        blocks.forEachIndexed { index, block ->
            when (block) {
                is AdvisoryBlock.Heading -> {
                    val topPad = if (index == 0) 0.dp else 4.dp
                    val headingSize = when (block.level) {
                        1 -> (baseFontSize.value + 1.5f).sp
                        2 -> (baseFontSize.value + 1.0f).sp
                        else -> (baseFontSize.value + 0.5f).sp
                    }
                    Text(
                        text = block.title,
                        fontSize = headingSize,
                        lineHeight = (headingSize.value * 1.35f).sp,
                        fontWeight = FontWeight.Bold,
                        color = ActionPointGreen,
                        modifier = Modifier.padding(top = topPad, bottom = 1.dp)
                    )
                }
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
                        isWarning = block.isWarning,
                        baseFontSize = baseFontSize,
                        textColor = contrastColor
                    )
                }
                is AdvisoryBlock.Table -> {
                    MarkdownTableItem(
                        headers = block.headers,
                        rows = block.rows,
                        baseFontSize = (baseFontSize.value - 2f).coerceAtLeast(12.5f).sp,
                        textColor = contrastColor
                    )
                }
                is AdvisoryBlock.Paragraph -> {
                    Text(
                        text = formatInlineActionPoints(block.content, textColor = contrastColor),
                        fontSize = baseFontSize,
                        lineHeight = (baseFontSize.value * 1.5f).sp,
                        color = contrastColor,
                        fontWeight = FontWeight.Normal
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
            .padding(vertical = 2.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top
    ) {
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
                fontWeight = FontWeight.Bold
            )
        }

        Text(
            text = formatInlineActionPoints(content, textColor = textColor),
            fontSize = baseFontSize,
            lineHeight = (baseFontSize.value * 1.5f).sp,
            color = textColor,
            fontWeight = FontWeight.Normal,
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
            .padding(start = 4.dp, top = 1.dp, bottom = 1.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top
    ) {
        Box(
            modifier = Modifier
                .padding(top = 8.dp)
                .size(6.dp)
                .clip(CircleShape)
                .background(ActionPointGreen)
        )

        Text(
            text = formatInlineActionPoints(content, textColor = textColor),
            fontSize = baseFontSize,
            lineHeight = (baseFontSize.value * 1.48f).sp,
            color = textColor,
            fontWeight = FontWeight.Normal,
            modifier = Modifier.weight(1f)
        )
    }
}

@Composable
private fun KeyActionBoxItem(
    label: String,
    content: String,
    isWarning: Boolean,
    baseFontSize: TextUnit,
    textColor: Color
) {
    val bg = if (isWarning) WarningBoxBg else Color(0xFFF0FDF4)
    val border = if (isWarning) WarningBoxBorder else Color(0xFFBBF7D0)
    val accent = if (isWarning) WarningBoxAccent else ActionPointGreen

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(bg)
            .border(1.dp, border, RoundedCornerShape(8.dp))
            .padding(horizontal = 12.dp, vertical = 8.dp)
    ) {
        Column {
            Text(
                text = label.uppercase(),
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold,
                color = accent
            )
            Spacer(modifier = Modifier.height(3.dp))
            Text(
                text = formatInlineActionPoints(content, textColor = textColor),
                fontSize = baseFontSize,
                lineHeight = (baseFontSize.value * 1.45f).sp,
                color = textColor,
                fontWeight = FontWeight.Medium
            )
        }
    }
}

@Composable
private fun MarkdownTableItem(
    headers: List<String>,
    rows: List<List<String>>,
    baseFontSize: TextUnit,
    textColor: Color
) {
    val scrollState = rememberScrollState()
    val colCount = maxOf(headers.size, rows.maxOfOrNull { it.size } ?: 0).coerceAtLeast(1)

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .border(1.dp, Color(0xFFD1FAE5), RoundedCornerShape(8.dp))
            .horizontalScroll(scrollState)
    ) {
        if (headers.isNotEmpty()) {
            Row(
                modifier = Modifier
                    .background(Color(0xFFECFDF5))
                    .padding(vertical = 6.dp, horizontal = 8.dp)
            ) {
                for (c in 0 until colCount) {
                    Text(
                        text = headers.getOrElse(c) { "" }.replace("**", "").trim(),
                        fontSize = baseFontSize,
                        fontWeight = FontWeight.Bold,
                        color = ActionPointGreen,
                        modifier = Modifier
                            .widthIn(min = 84.dp, max = 160.dp)
                            .padding(horizontal = 6.dp)
                    )
                }
            }
            HorizontalDivider(color = Color(0xFFD1FAE5), thickness = 1.dp)
        }

        rows.forEachIndexed { rIdx, row ->
            val rowBg = if (rIdx % 2 == 1) Color(0xFFF8FAFC) else Color.White
            Row(
                modifier = Modifier
                    .background(rowBg)
                    .padding(vertical = 6.dp, horizontal = 8.dp)
            ) {
                for (c in 0 until colCount) {
                    Text(
                        text = row.getOrElse(c) { "" }.replace("**", "").trim(),
                        fontSize = baseFontSize,
                        color = textColor,
                        fontWeight = if (c == 0) FontWeight.SemiBold else FontWeight.Normal,
                        modifier = Modifier
                            .widthIn(min = 84.dp, max = 160.dp)
                            .padding(horizontal = 6.dp)
                    )
                }
            }
            if (rIdx < rows.lastIndex) {
                HorizontalDivider(color = Color(0xFFE2E8F0), thickness = 0.5.dp)
            }
        }
    }
}

/**
 * Parses markdown bold (**text**), inline code (`code`), and key prefixes into AnnotatedString
 * without exposing raw Markdown syntax to the farmer.
 */
private fun formatInlineActionPoints(
    rawText: String,
    textColor: Color
) = buildAnnotatedString {
    val clean = rawText.trim()
    // Tokenize **bold** and `code`
    val tokenRegex = Regex("""(\*\*[^*]+\*\*|`[^`]+`)""")
    var cursor = 0
    val matches = tokenRegex.findAll(clean).toList()

    fun appendPlainSegment(segment: String) {
        val stripped = segment.replace("**", "").replace("`", "")
        val colonIndex = stripped.indexOf(':')
        if (cursor == 0 && colonIndex in 1..28 && !stripped.take(colonIndex).contains("\n")) {
            val prefix = stripped.substring(0, colonIndex + 1)
            val rest = stripped.substring(colonIndex + 1)
            withStyle(SpanStyle(fontWeight = FontWeight.Bold, color = ActionPointGreen)) {
                append(prefix)
            }
            withStyle(SpanStyle(fontWeight = FontWeight.Normal, color = textColor)) {
                append(rest)
            }
        } else {
            withStyle(SpanStyle(fontWeight = FontWeight.Normal, color = textColor)) {
                append(stripped)
            }
        }
    }

    for (m in matches) {
        if (m.range.first > cursor) {
            appendPlainSegment(clean.substring(cursor, m.range.first))
        }
        val token = m.value
        if (token.startsWith("**") && token.endsWith("**")) {
            withStyle(SpanStyle(fontWeight = FontWeight.Bold, color = ActionPointGreen)) {
                append(token.substring(2, token.length - 2))
            }
        } else if (token.startsWith("`") && token.endsWith("`")) {
            withStyle(
                SpanStyle(
                    fontFamily = FontFamily.Monospace,
                    fontWeight = FontWeight.SemiBold,
                    background = Color(0xFFF1F5F9),
                    color = ActionPointGreen
                )
            ) {
                append(" ${token.substring(1, token.length - 1)} ")
            }
        }
        cursor = m.range.last + 1
    }

    if (cursor < clean.length) {
        appendPlainSegment(clean.substring(cursor))
    }
}

/**
 * Splits raw advice into structured blocks (Headings, Numbered steps, bullets, action boxes, tables, paragraphs).
 */
internal fun parseAdvisoryBlocks(text: String): List<AdvisoryBlock> {
    if (text.isBlank()) return emptyList()

    val normalized = splitInlineNumberedSteps(text)
    val lines = normalized.lines()
    val blocks = mutableListOf<AdvisoryBlock>()
    var currentParagraph = StringBuilder()
    var i = 0

    fun flushParagraph() {
        if (currentParagraph.isNotBlank()) {
            blocks.add(AdvisoryBlock.Paragraph(currentParagraph.toString().trim()))
            currentParagraph = StringBuilder()
        }
    }

    val mdHeadingRegex = Regex("""^(#{1,4})\s+(.+)$""")
    val boldHeadingRegex = Regex("""^\*\*([^*]{2,60})\*\*:?\s*$""")
    val stepRegex = Regex("""^(?:(?:\*\*)?(?:Step|దశ|चरण)\s*(\d+)[\.:]?|(\d{1,2})[\.\):\-]|\((\d{1,2})\))\s*(.*)$""", RegexOption.IGNORE_CASE)
    val bulletRegex = Regex("""^[\*\-•▪]\s*(.*)$""")
    val actionBoxRegex = Regex("""^(?:\[Verified:\s*([^\]]+)\]|\*\*(Important|Important Precautions|Warning|Precautions|హెచ్చరిక|గమనిక|Dosage|మోతాదు|Action|సూచన|सावधानी)\*\*:?\s*(.+))$""", RegexOption.IGNORE_CASE)
    val tableRowRegex = Regex("""^\|(.+)\|$""")
    val tableSepRegex = Regex("""^\|(?:\s*:?-+:?\s*\|)+\s*$""")

    while (i < lines.size) {
        val trimmed = lines[i].trim()
        if (trimmed.isBlank()) {
            flushParagraph()
            i++
            continue
        }

        // 1. Markdown Table
        if (tableRowRegex.matches(trimmed)) {
            flushParagraph()
            val rawRows = mutableListOf<List<String>>()
            var headers: List<String> = emptyList()
            while (i < lines.size && tableRowRegex.matches(lines[i].trim())) {
                val rowLine = lines[i].trim()
                if (tableSepRegex.matches(rowLine)) {
                    if (headers.isEmpty() && rawRows.isNotEmpty()) {
                        headers = rawRows.removeAt(rawRows.lastIndex)
                    }
                    i++
                    continue
                }
                val cells = rowLine.trim('|').split('|').map { it.trim() }
                rawRows.add(cells)
                i++
            }
            if (headers.isEmpty() && rawRows.isNotEmpty()) {
                headers = rawRows.removeAt(0)
            }
            blocks.add(AdvisoryBlock.Table(headers = headers, rows = rawRows))
            continue
        }

        // 2. Markdown Heading (#, ##, ###)
        val mdHeadingMatch = mdHeadingRegex.find(trimmed)
        if (mdHeadingMatch != null) {
            flushParagraph()
            val level = mdHeadingMatch.groupValues[1].length
            val title = mdHeadingMatch.groupValues[2].replace("**", "").trim()
            blocks.add(AdvisoryBlock.Heading(level = level, title = title))
            i++
            continue
        }

        // 3. Action / Precaution Box
        val actionBoxMatch = actionBoxRegex.find(trimmed)
        if (actionBoxMatch != null) {
            flushParagraph()
            val label = actionBoxMatch.groupValues[1].ifBlank { actionBoxMatch.groupValues[2] }.trim()
            val content = actionBoxMatch.groupValues[3].ifBlank { trimmed }.trim()
            val isWarn = label.lowercase() in setOf("important", "important precautions", "warning", "precautions", "హెచ్చరిక", "గమనిక", "सावधानी")
            blocks.add(AdvisoryBlock.KeyActionBox(label = label, content = content, isWarning = isWarn))
            i++
            continue
        }

        // 4. Standalone Bold Heading (**Direct Answer**, **Recommended Steps**)
        val boldHeadingMatch = boldHeadingRegex.find(trimmed)
        if (boldHeadingMatch != null) {
            flushParagraph()
            blocks.add(AdvisoryBlock.Heading(level = 2, title = boldHeadingMatch.groupValues[1].trim()))
            i++
            continue
        }

        // 5. Numbered Step
        val stepMatch = stepRegex.find(trimmed)
        if (stepMatch != null) {
            flushParagraph()
            val stepNum = stepMatch.groupValues[1]
                .ifBlank { stepMatch.groupValues[2] }
                .ifBlank { stepMatch.groupValues[3] }
            val stepContent = stepMatch.groupValues[4].trim()
            blocks.add(AdvisoryBlock.NumberedStep(stepNumber = stepNum, content = stepContent))
            i++
            continue
        }

        // 6. Bullet Point
        val bulletMatch = bulletRegex.find(trimmed)
        if (bulletMatch != null) {
            flushParagraph()
            blocks.add(AdvisoryBlock.BulletPoint(content = bulletMatch.groupValues[1].trim()))
            i++
            continue
        }

        // 7. Regular paragraph line
        if (currentParagraph.isNotEmpty()) {
            currentParagraph.append(" ")
        }
        currentParagraph.append(trimmed)
        i++
    }

    flushParagraph()
    return blocks
}
