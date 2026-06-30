# Research Report Audit System - Specification

## 1. Project Overview

**Project Name**: Research Report Audit System (研报审核系统)
**Type**: Web Application (Flask + HTML/CSS/JS)
**Core Functionality**: Upload research reports, auto-analyze chapters, verify claims via web search, review and annotate content
**Target Users**: Research analysts, editors, compliance reviewers

## 2. UI/UX Specification

### Layout Structure

**Main Layout (Two-Panel)**:
- Left panel (280px): Chapter navigation tree
- Right panel (flex): Document content and review area
- Top header (60px): App title and actions

**Upload Page**:
- Centered card (max-width 600px)
- Drag-and-drop zone
- Text input area
- Submit button

### Responsive Breakpoints
- Desktop: > 1024px (full two-panel)
- Tablet: 768-1024px (collapsible sidebar)
- Mobile: < 768px (stacked layout)

### Visual Design

**Color Palette**:
- Primary: #1a5f7a (deep teal)
- Secondary: #2d3748 (charcoal)
- Accent: #e53e3e (red for warnings)
- Success: #38a169 (green)
- Background: #f7fafc (light gray)
- Surface: #ffffff (white)
- Border: #e2e8f0 (light border)
- Text Primary: #1a202c
- Text Secondary: #718096

**Typography**:
- Headings: "Source Han Sans", "PingFang SC", sans-serif
- Body: "Noto Sans SC", "Microsoft YaHei", sans-serif
- Monospace: "JetBrains Mono", monospace (for code/data)
- Base size: 14px
- Line height: 1.6

**Spacing System**:
- Base unit: 4px
- xs: 4px, sm: 8px, md: 16px, lg: 24px, xl: 32px

**Visual Effects**:
- Card shadows: 0 2px 8px rgba(0,0,0,0.08)
- Hover shadows: 0 4px 16px rgba(0,0,0,0.12)
- Border radius: 6px (cards), 4px (buttons/inputs)
- Transitions: 200ms ease

### Components

**Chapter Tree (Left Panel)**:
- Expandable/collapsible nodes
- Status indicators (pending/reviewing/approved/flagged)
- Hover highlight: #edf2f7
- Active: #e6fffa with left border accent

**Document Content (Right Panel)**:
- Title area with chapter number
- Content body (similar to Word)
- Toolbar: highlight, comment, approve, flag

**Review Panel**:
- Claim extraction display
- Search results cards
- Argument strength meter (1-5)
- Suggestions list
- Action buttons

**Status Badges**:
- Pending: #ed8936 (orange)
- Reviewing: #4299e1 (blue)
- Approved: #38a169 (green)
- Flagged: #e53e3e (red)

## 3. Functionality Specification

### Core Features

**1. Document Upload**:
- Accept .docx files via drag-drop or file picker
- Accept plain text input
- Parse document using python-docx
- Extract chapter headings automatically

**2. Chapter Analysis**:
- Detect chapter structure (H1, H2, H3 levels)
- Extract key sentences as potential claims
- Generate chapter summary

**3. Claim Verification**:
- Extract key claims from each chapter
- Use DuckDuckGo API for web search
- Display top 5 search results per claim
- Show relevance score

**4. Argument Analysis**:
- Analyze argument strength (1-5 scale)
- Detect weak claims, unsupported statements
- Generate improvement suggestions

**5. Review Interface**:
- Add comments/annotations
- Approve or flag chapters
- Track review status per chapter
- Export review summary

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Main page |
| GET | `/upload` | Upload page |
| POST | `/api/upload` | Upload document |
| POST | `/api/analyze` | Start analysis |
| GET | `/api/chapters` | List chapters |
| GET | `/api/chapter/<id>` | Get chapter details |
| POST | `/api/chapter/<id>/comment` | Add comment |
| POST | `/api/chapter/<id>/status` | Update status |

### Data Structures

```python
Chapter:
  - id: int
  - title: str
  - level: int (1-3)
  - content: str
  - claims: List[Claim]
  - status: str (pending/reviewing/approved/flagged)
  - comments: List[Comment]
  - analysis: AnalysisResult

Claim:
  - text: str
  - search_results: List[SearchResult]
  - relevance: float

SearchResult:
  - title: str
  - url: str
  - snippet: str
  - relevance: float

Comment:
  - id: int
  - text: str
  - created_at: datetime
```

## 4. Acceptance Criteria

### Visual Checkpoints
- [ ] Upload page shows drag-drop zone with icon
- [ ] Main page has two-panel layout
- [ ] Chapter tree shows expand/collapse
- [ ] Status badges display correctly
- [ ] Review panel shows search results as cards
- [ ] All hover states work

### Functional Checkpoints
- [ ] Can upload .docx file successfully
- [ ] Can input text directly
- [ ] Chapters are extracted correctly
- [ ] Claims are identified from content
- [ ] Search returns results (using DuckDuckGo)
- [ ] Can add comments to chapters
- [ ] Can change chapter status
- [ ] Analysis shows suggestions

### Technical Checkpoints
- [ ] Flask server starts without errors
- [ ] All API endpoints respond correctly
- [ ] No console errors in browser
- [ ] Responsive layout works