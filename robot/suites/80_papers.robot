*** Settings ***
Documentation       Papers from arXiv (a mock arXiv and Hugging Face): the most popular papers, search, import as
...                 an ink page with the paper's details, opening it again, adding a paper's pages to an ink page.
...                 On an e-ink, Boox-sized window.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment For Papers
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    papers


*** Variables ***
${RIBBON}       .side-dock-ribbon-action[aria-label="Import a paper from arXiv"]
${NAME}         Attention Is All You Need - Again
${PAPER}        Papers/Attachments/${NAME}.ink.md


*** Test Cases ***
With Nothing Searched The Most Popular Papers Are Listed
    [Documentation]    The ribbon button opens the search; each card shows title, authors, date and an
    ...    Import button; Load more adds the next papers and goes away at the end.
    Click    ${RIBBON}
    ${list}=    Wait For Paper Cards    20
    Should Be Equal    ${list}[heading]    Most popular papers
    Should Be Equal    ${list}[cards][0][title]    Popular paper 1
    Should Be True    ${list}[cards][0][abstract]
    Should Match Regexp    ${list}[cards][0][meta]    Ada Lovelace, Alan Turing
    Should Contain    ${list}[cards][0][meta]    2026-10-20
    Should Be Equal    ${list}[cards][0][button]    Import
    Should Be True    ${list}[more]    a Load more button
    Click    .ink-arxiv-card:nth-of-type(1) .ink-arxiv-card-abstract
    Remove Notices
    Take Screenshot    arxiv-popular
    Click    .ink-arxiv-more
    ${list}=    Wait For Paper Cards    23
    Should Not Be True    ${list}[more]

A Search Lists The Papers ArXiv Finds And Import Opens One As An Ink Page
    Run Command    ink-notebook:import-arxiv
    Wait For Paper Cards    20
    Reset Paper Requests
    ${list}=    Search Papers    "attention" transformer    2
    Should Match Regexp    ${list}[heading]    ^Results for
    Should Be Equal    ${list}[cards][0][title]    Attention Is All You Need: Again
    Should Contain    ${list}[cards][0][meta]    et al.
    Should Contain    ${list}[sub]    2 papers
    ${requests}=    Get Paper Requests
    Should Contain Match    ${requests}    *search_query=all%3A%22attention%22%20AND%20all%3Atransformer*
    Take Screenshot    arxiv-search
    Click    .ink-arxiv-card:nth-of-type(1) .ink-arxiv-import
    Wait For View    ink-notebook    ${PAPER}

Its Pages Are The Pages Of The Downloaded PDF
    ${pages}=    Get Pdf Pages Of Ink Page    Papers/Attachments/${NAME}.pdf
    Length Should Be    ${pages}    3
    FOR    ${i}    ${page}    IN ENUMERATE    @{pages}
        Should Be Equal    ${page}[kind]    pdf
        Should Be Equal    ${page}[path]    Papers/Attachments/${NAME}.pdf
        Should Be Equal As Integers    ${page}[page]    ${i + 1}
    END

The Text Page Has The Paper's Title, Authors, ArXiv Id And Abstract
    ${fm}=    Get Frontmatter    Papers/${NAME}.md
    Should Be Equal    ${fm}[title]    Attention Is All You Need: Again
    Length Should Be    ${fm}[authors]    4
    Should Be Equal    ${fm}[arxiv]    2401.00001v2
    Vault File Should Contain    Papers/${NAME}.md    > [!abstract]- Abstract\n> We revisit attention for &lt;e-ink> tablets

The Search Closes After The Import
    Element Should Not Exist    .ink-arxiv-modal

You Can Write On The Paper
    Write Word    120    300    260    40
    Page Should Have    index=0    strokes=1
    Take Screenshot    eink-paper

A Pasted ArXiv Link Finds That Paper And A Paper Imported Before Shows Open
    Run Command    ink-notebook:import-arxiv
    Wait For Paper Cards    20
    Reset Paper Requests
    ${list}=    Search Papers    https://arxiv.org/abs/2401.00001    1
    ${requests}=    Get Paper Requests
    Should Contain Match    ${requests}    *id_list=2401.00001*
    Should Be Equal    ${list}[cards][0][title]    Attention Is All You Need: Again
    Should Be Equal    ${list}[cards][0][button]    Open

Open Goes To Its Ink Page Without A Second Copy
    ${before}=    Get Vault Files
    Open File    ${NOTEBOOK}
    Run Command    ink-notebook:import-arxiv
    Wait For Paper Cards    20
    Search Papers    2401.00001    1
    Click    .ink-arxiv-card:nth-of-type(1) .ink-arxiv-import
    Wait For View    ink-notebook    ${PAPER}
    ${after}=    Get Vault Files
    Lists Should Be Equal    ${before}    ${after}

From An Ink Page The Papers' Pages Are Added To It
    Open File    ${NOTEBOOK}
    ${before}=    Get Page Info
    Open Paper Search For This Ink Page
    ${list}=    Wait For Paper Cards    20
    Should Be Equal    ${list}[cards][1][button]    Add pages
    Click    .ink-arxiv-card:nth-of-type(2) .ink-arxiv-import
    VAR    ${first}    ${before}[pages]
    ${now}=    Wait Until Ink Page Has Pages    ${{ $first + 3 }}
    Should Be Equal As Integers    ${now}[at]    ${first}    it goes to the first added page
    Should Be Equal    ${now}[bgs][${first}][path]    Ink/Attachments/Popular paper 2.pdf

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment For Papers
    Open Test Environment
    Set Plugin Settings    einkMode=on
    Set Window Size    702    936
    ${path}=    Open Ink Page
    VAR    ${NOTEBOOK}    ${path}    scope=SUITE
