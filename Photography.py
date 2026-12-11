import sys
from gui_change_support import add_snippets_path

add_snippets_path()

try:
    import gSheets_ServAcc
except ImportError as error:
    raise SystemExit(f"Could not load Google Sheets authentication from the Assets share: {error}") from error
import gspread
from pathlib import Path
import os
from datetime import date, datetime

try:
    gc = gSheets_ServAcc.gServAcc()
except Exception as error:
    raise SystemExit(f"Could not authenticate with Google Sheets: {error}") from error

templatePhotographySheetID = "1pVugzeOnS_KcLgMZmQZxQNe2biy2-DGN-bpMv01X92U"
templateProgressSheetID = "1aQTmF1yTx0jQys_Q3kI-53px5WoG6fxypCc3J37wd_c"
user = ""
pMUser = ""


def copyPhotogBriefSheet(jobName, projectManager):

    global user
    global pMUser

    match projectManager:
        case "Mariusz Podkrolewicz":
            user = "m.podkrolewicz"
            pMUser= "Podkrolewicz, Mariusz"
        case "John Porter":
            user = "j.porter"
            pMUser= "Porter, John"
        case "Nikki Arora":
            user = "n.arora"
            pMUser= "Arora, Niharika"
        case "Anna Perela":
            user = 'a.perela'
            pMUser= "Perela, Anna"
        case "Jeh Cornish":
            user = 'j.cornish'
            pMUser= "Cornish, Jeh"
        case "Anthony Lester (Testing)":
            user = 'a.lester'
            pMUser= "Lester, Anthony"
        case "Theodore Harding":
            user = 't.harding'
            pMUser= "Harding, Theodore"
        case _:
            user = 'a.lester'
            pMUser= "Lester, Anthony"

    newSheet = gc.copy(templatePhotographySheetID, title=jobName + "_Photog_Brief", copy_permissions=False, folder_id=None, copy_comments=True)
    newSheet.share(email_address="r.sanmuganathan@cityscapedigital.co.uk", perm_type="user", role="writer", notify=True)

    return newSheet.id

def copyProgressSheet(jobName, projectManager):
    
    global user
    global pMUser

    match projectManager:
        case "Mariusz Podkrolewicz":
            user = "m.podkrolewicz"
            pMUser= "Podkrolewicz, Mariusz"
        case "John Porter":
            user = "j.porter"
            pMUser= "Porter, John"
        case "Nikki Arora":
            user = "n.arora"
            pMUser= "Arora, Niharika"
        case "Anna Perela":
            user = 'a.perela'
            pMUser= "Perela, Anna"
        case "Jeh Cornish":
            user = 'j.cornish'
            pMUser= "Cornish, Jeh"
        case "Anthony Lester (Testing)":
            user = 'a.lester'
            pMUser= "Lester, Anthony"
        case "Theodore Harding":
            user = 't.harding'
            pMUser= "Harding, Theodore"
        case _:
            user = 'a.lester'
            pMUser= "Lester, Anthony"   

    newSheet = gc.copy(templateProgressSheetID,title=jobName + " - Progress Sheet" ,copy_permissions=False,folder_id=None,copy_comments=True)
    newSheet.share(email_address="r.sanmuganathan@cityscapedigital.co.uk", perm_type="user", role="writer", notify=True)
    return newSheet.id

""" def getProjectDetails(crmNumber):
    ##GET ALL RECORDS FROM PROGRESS SHEET DIRECTORY
    projProgSheetDirID = "14uNYnniWnGTOqvzMS3NnZH7Hyh5fG2ev1ur1BQxpWHk"
    sh = gc.open_by_key(projProgSheetDirID)
    wks = sh.worksheet("CRM DATA")
    list_of_dicts = wks.get_all_records()

    for list in list_of_dicts:
        if list.get("detail_WBS1") == crmNumber:
            return list """

def putprjDatatoSheet(sheetID, title, data):
    sh = gc.open_by_key(sheetID)
    wks = sh.worksheet("Overview")
    titleCell = wks.find(title)
    column = titleCell.col+1
    row = titleCell.row
    wks.update_cell(row,column,data)

def addDetailsToDirectorySheet(jobName, newProgressSheetID, newPhotoSheetID, crm_number):
    directorySheetID = "14uNYnniWnGTOqvzMS3NnZH7Hyh5fG2ev1ur1BQxpWHk" ##Progress Sheet Directory Sheet ID
    OSuser = os.getenv('username')
    today = date.today()
    formatted_date = today.strftime("%d/%m/%Y")

    sh = gc.open_by_key(directorySheetID)
    wks = sh.worksheet("Directory")
    
    jobNameAR = jobName.split('_')
    jNum = jobNameAR[0]
    jobNameAR.pop(0)
    jName = '_'.join(jobNameAR)

    allvalues= wks.get_values()
    v = len(allvalues)+1
    values = [[formatted_date,OSuser,crm_number,jNum,jName,newProgressSheetID,None,pMUser,newPhotoSheetID,None]]

    startcell = 'A'+str(v)
    end_cell = gspread.utils.rowcol_to_a1(v, len(values[0]))
    range_str = f"{startcell}:{end_cell}"
    wks.update(range_name=range_str, values=values, raw=False)

def addToNewSheet(jobName, newSheetID):
    sh = gc.open_by_key(newSheetID)
    wks = sh.worksheet("Brief")

    jobNameAR = jobName.split('_')
    jNum = jobNameAR[0]
    jobNameAR.pop(0)
    jName = '_'.join(jobNameAR)

    wks.update(range_name='A2', values=[[jNum]])
    wks.update(range_name='B2', values=[[pMUser]])
    wks.update(range_name='B9', values=[["=ARRAYFORMULA( COUNTA(B10:B) )"]], raw=False)
    wks.update(range_name='C9', values=[["=TEXTJOIN(\",\",1,UNIQUE(C10:C))"]], raw=False)
    wks.update(range_name='D9', values=[["=ARRAYFORMULA(IFS(AND(COUNTIF(D10:D,\"AVR1\"),COUNTIF(D10:D,\"AVR3\")),\"Both\",AND(COUNTIF(D10:D,\"AVR1\"),NOT(COUNTIF(D10:D,\"AVR3\"))),\"AVR1\",AND(NOT(COUNTIF(D10:D,\"AVR1\")),COUNTIF(D10:D,\"AVR3\")),\"AVR3\",COUNTIF(D10:D,\"\"),\"\"))"]], raw=False)
    wks.update(range_name='F9', values=[["=ARRAYFORMULA(IF(COUNTIF(F10:F, \"To be arranged\"), \"Yes\", \"No\"))"]], raw=False)
    wks.update(range_name='H9', values=[["=IF(SUMPRODUCT(--(H10:H<>\"\"))=0, \"No\", \"Yes\")"]], raw=False)
    wks.update(range_name='K9', values=[["Notes Summary:"]])


def addToOverviewPhotogSheet(jobName, newSheetID, progressSheetID):
    overviewSheetID = "17aIFqnVbqpTOAgIL27iqdx4BlYNpU300_FPBah004GY"
    timestamp = datetime.now()
    formatted_timestamp = timestamp.strftime("%d/%m/%Y %H:%M:%S")
    userEmail = user + "@cityscapedigital.co.uk"
    sheetURL = "https://docs.google.com/spreadsheets/d/" + newSheetID
    progressSheetURL = "https://docs.google.com/spreadsheets/d/" + progressSheetID

    sh = gc.open_by_key(overviewSheetID)
    wks = sh.worksheet("Briefs")

    jobNameAR = jobName.split('_')
    jNum = jobNameAR[0]
    jobNameAR.pop(0)
    jName = '_'.join(jobNameAR)

    allvalues= wks.get_values()
    v = len(allvalues)+1
    values = [[None, formatted_timestamp, userEmail, None, jNum, jName, sheetURL, progressSheetURL, pMUser, None, None, None, None, None, None, None]]

    startcell = 'A'+str(v)
    end_cell = gspread.utils.rowcol_to_a1(v, len(values[0]))
    range_str = f"{startcell}:{end_cell}"
    wks.update(range_name=range_str, values=values, raw=False)



project = "9999_testing_Rishihan"
project_manager = "Anthony Lester (Testing)"

try:
    newPhotoSheetID = copyPhotogBriefSheet(project, project_manager)
    newProgressSheetID = copyProgressSheet(project, project_manager)

    addDetailsToDirectorySheet(project, newProgressSheetID, newPhotoSheetID, None)
    putprjDatatoSheet(newProgressSheetID, 'Project Name', project)
    putprjDatatoSheet(newProgressSheetID, 'Project Manager', project_manager)

    addToNewSheet(project, newPhotoSheetID)
    addToOverviewPhotogSheet(project, newPhotoSheetID, newProgressSheetID)
except Exception as error:
    raise SystemExit(f"Photography setup stopped for {project}: {error}. Check for partial changes before retrying.") from error
