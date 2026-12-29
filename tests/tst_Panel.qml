import QtQuick
import QtTest

Item {
    id: host
    width: 890
    height: 924
    Component { id: subject; MatchPanel { anchors.fill: parent; opened: true; manifest: ({version:"1.3.0"}) } }
    TestCase {
        name: "Matchmaker"
        when: windowShown
        property var panel
        function init() {
            panel = createTemporaryObject(subject,host)
            verify(!!panel)
            panel.rows = ["fits","compatible","nomatch","wontrun","failed"].map((verdict,i)=>({
                name:["Zulu","Alpha","Test","Gamma","Delta"][i],id:"test."+i,verdict:verdict,
                author:"Example",category:"Hardware",description:"Sample",why:"Reason",
                status:i===4?"Compatibility failed":i===1?"Manual setup":"Available",
                compat:i===1?"needs-fixes":"ready",version:"1.2.0",localVersion:i===0?"1.1.0":"",
                installed:i===0,upgrade:i===0,change:i===1?"new":"",tags:["tag"+i]
            }))
            panel.counts = {fits:1,compatible:1,nomatch:1,wontrun:1,failed:1}
            panel.favorites = ["test.0","test.4"]
            panel.categories = ["Hardware"]
            panel.catalogInfo = {count:5,fetched:1,hasBaseline:true}
            wait(10)
        }
        function test_views() {
            const expected = [1,3,1,1,2,1,1,1]
            for(let i=0;i<8;i++) {
                panel.section=i
                compare(panel.results.length,expected[i])
                compare(panel.sectionCount(i),expected[i])
                if(i<2) verify(!panel.results.some(row=>row.verdict==="failed"))
            }
            verify(panel.versionLine(panel.rows[0]).includes("Update available"))
        }
        function test_filters() {
            panel.section=1
            panel.alphabetical=true
            compare(panel.results[0].name,"Alpha")
            panel.manualOnly=true
            compare(panel.results.length,1)
            panel.manualOnly=false
            panel.readyOnly=true
            compare(panel.results.length,2)
            panel.testSearch="tag2"
            compare(panel.results[0].id,"test.2")
            panel.testSearch=""
            panel.category="Other"
            panel.section=4
            compare(panel.category,"")
            compare(panel.readyOnly,false)
        }
        function test_saved() {
            panel.toggleSave("test.1")
            compare(panel.testWriter.command.slice(-2),["save","test.1"])
            panel.testWriter.stdout.read('{"favorites":["test.1"]}')
            panel.testWriter.finish()
            panel.section=4
            compare(panel.results[0].id,"test.1")
            panel.toggleSave("test.1")
            compare(panel.testWriter.command.slice(-2),["forget","test.1"])
        }
        function test_compare_data() {
            return [{tag:"compact",w:660,h:700},{tag:"desktop",w:890,h:924}]
        }
        function test_compare(data) {
            host.width=data.w
            host.height=data.h
            for(let i=0;i<4;i++) panel.toggleCompare("test."+i)
            compare(panel.compared.length,3)
            panel.comparing=true
            wait(40)
            panel.toggleCompare("test.1")
            compare(panel.compared.length,2)
            panel.toggleCompare("test.0")
            compare(panel.comparing,false)
        }
        function test_timeout_recovery() {
            panel.load(true)
            panel.testWatchdog.triggered()
            tryVerify(()=>panel.testBackend.command.slice(-1)[0]==="scan")
            compare(panel.message,"Refresh timed out")
        }
    }
}
