package com.bolkisan.farmer

import com.bolkisan.farmer.presentation.common.AdvisoryBlock
import com.bolkisan.farmer.presentation.common.deduplicateCitations
import com.bolkisan.farmer.presentation.common.parseAdvisoryBlocks
import com.bolkisan.farmer.presentation.common.splitInlineNumberedSteps
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ChatUiFormattingTest {

    @Test
    fun `short factual answer parses as clean paragraph`() {
        val blocks = parseAdvisoryBlocks("Apply recommended dose only after soil test.")
        assertEquals(1, blocks.size)
        assertTrue(blocks[0] is AdvisoryBlock.Paragraph)
    }

    @Test
    fun `inline concatenated numbered steps split onto separate steps without breaking decimals`() {
        val raw = "1. Get your soil tested at a recognized lab. 2. Add 2.5 tons of FYM per acre. 3. Grow green manure crops."
        val split = splitInlineNumberedSteps(raw)
        val blocks = parseAdvisoryBlocks(split)
        assertEquals(3, blocks.size)
        assertTrue(blocks.all { it is AdvisoryBlock.NumberedStep })
        assertEquals("2.5 tons of FYM per acre.", (blocks[1] as AdvisoryBlock.NumberedStep).content.substringAfter("Add "))
    }

    @Test
    fun `bullet points and headings parse without raw markdown syntax`() {
        val raw = """
            ## Direct Answer
            Improve soil fertility with organic matter.

            **Recommended Steps**
            - Test soil pH before sowing
            - Apply well-decomposed compost

            **Important Precautions**: Avoid over-applying urea during flowering.
        """.trimIndent()
        val blocks = parseAdvisoryBlocks(raw)
        assertTrue(blocks[0] is AdvisoryBlock.Heading)
        assertEquals("Direct Answer", (blocks[0] as AdvisoryBlock.Heading).title)
        assertTrue(blocks[1] is AdvisoryBlock.Paragraph)
        assertTrue(blocks[2] is AdvisoryBlock.Heading)
        assertTrue(blocks[3] is AdvisoryBlock.BulletPoint)
        assertTrue(blocks[4] is AdvisoryBlock.BulletPoint)
        assertTrue(blocks[5] is AdvisoryBlock.KeyActionBox)
        assertTrue((blocks[5] as AdvisoryBlock.KeyActionBox).isWarning)
    }

    @Test
    fun `markdown table parses headers and rows cleanly`() {
        val raw = """
            | Market | Distance | Modal Price |
            | :--- | :---: | :---: |
            | Bowenpally | 18 km | ₹1450 |
            | Gudimalkapur | 26 km | ₹1400 |
        """.trimIndent()
        val blocks = parseAdvisoryBlocks(raw)
        assertEquals(1, blocks.size)
        val table = blocks[0] as AdvisoryBlock.Table
        assertEquals(listOf("Market", "Distance", "Modal Price"), table.headers)
        assertEquals(2, table.rows.size)
        assertEquals("Bowenpally", table.rows[0][0])
    }

    @Test
    fun `multilingual telugu and hindi numbered steps parse cleanly`() {
        val te = "1. నేల పరీక్ష చేయించండి. 2. సేంద్రీయ ఎరువు వేయండి."
        val hi = "1. मिट्टी की जांच कराएं। 2. जैविक खाद डालें।"
        assertEquals(2, parseAdvisoryBlocks(te).count { it is AdvisoryBlock.NumberedStep })
        assertEquals(2, parseAdvisoryBlocks(hi).count { it is AdvisoryBlock.NumberedStep })
    }

    @Test
    fun `deduplicateCitations removes repeated identical and whitespace-variant sources`() {
        val raw = listOf(
            "ICAR Crop Master 2025",
            "ICAR Crop Master 2025",
            "  ICAR   Crop Master 2025 ",
            "PJTSAU Package of Practices",
            "",
            "PJTSAU Package of Practices"
        )
        val deduped = deduplicateCitations(raw)
        assertEquals(listOf("ICAR Crop Master 2025", "PJTSAU Package of Practices"), deduped)
    }
}
