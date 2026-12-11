/* DEV ONLY mock of LabnyomEngine (used by build.js only when src/engine.js is missing). */
(function(g){
  var REF = {"formatum": "MKIK-ESG-2026", "ceg": "01", "ertekek": {"E01": 78.512, "E02": 0.0, "E03": 402.44, "E04": 0.0, "E05": 96.0685, "E06": 10.353069999999999, "E07": 0.0, "E08": 587.37357, "E09": 0.0, "E10": 587.37357, "E11": 0.0, "G01": 109.475188, "G02": 18.057760000000002, "G03": 127.532948, "G04": 0.4082360691421255, "T01": 1850, "T02": 1420, "T03": false, "V01": 733, "H01": 19.432, "H02": 0.0, "H03": 19.432, "H04": 13.254, "H05": 0.0, "H06": 6.178, "H07": 68.20708110333472, "M01": 18, "M02": 12, "M03": 6, "M04": 33.33333333333333, "M05": 14, "M06": 4, "M07": 17, "M08": 1, "M09": 3, "M10": 16.216216216216218, "S01": 1, "S02": 0, "S03": 34227, "S04": 29.21670026587197, "J01": true, "J02": 11.004482136547063, "J03": 0.0, "J04": 15.666666666666666, "J05": 13.333333333333334, "J06": 14.88888888888889, "C01": 0, "C02": 0, "P01": false, "P02": false, "P03": true, "P04": false, "P05": false, "P06": false}, "anomaliak": ["HELYESBITO_SZAMLA", "HIANYZO_SZAMLA"]};
  var FIELDS = (g.LABNYOM_MEZOK && g.LABNYOM_MEZOK.mezok) || [];
  function rnd(v,d){var p=Math.pow(10,d);return Math.round(v*p)/p;}
  function compute(docs, answers, opts){
    answers = answers || {};
    var e = JSON.parse(JSON.stringify(REF.ertekek));
    var qs = [
      {id:'P01',kerdes:'Van írásos környezetvédelmi szabályzatuk vagy politikájuk?',tipus:'igen_nem',mezok:['P01'],kotelezo:true,ok:'Dokumentumból nem derül ki.'},
      {id:'P02',kerdes:'Van tanúsított környezetirányítási rendszerük (pl. ISO 14001)?',tipus:'igen_nem',mezok:['P02'],kotelezo:true,ok:'Dokumentumból nem derül ki.'},
      {id:'P03',kerdes:'Van írásos munkavédelmi szabályzatuk?',tipus:'igen_nem',mezok:['P03'],kotelezo:true},
      {id:'P04',kerdes:'Van etikai kódexük vagy korrupcióellenes szabályzatuk?',tipus:'igen_nem',mezok:['P04'],kotelezo:true},
      {id:'P05',kerdes:'Működtetnek visszaélés-bejelentési rendszert?',tipus:'igen_nem',mezok:['P05'],kotelezo:true},
      {id:'P06',kerdes:'Van beszállítói magatartási kódexük?',tipus:'igen_nem',mezok:['P06'],kotelezo:true},
      {id:'C01',kerdes:'Hány korrupció/vesztegetés miatti elítélés volt?',tipus:'szam',mezok:['C01'],kotelezo:true,alapertelmezett:0,egyseg:'db'},
      {id:'C02',kerdes:'Mekkora korrupció miatti bírságot szabtak ki?',tipus:'szam',mezok:['C02'],kotelezo:true,alapertelmezett:0,egyseg:'Ft'},
      {id:'T03',kerdes:'Működik a telephely védett természeti terület 1 km-es körzetében?',tipus:'igen_nem',mezok:['T03'],kotelezo:true},
      {id:'HIANYZO:villamos_energia/2025-05',kerdes:'Hiányzik a 2025. májusi villanyszámla. Benne van a júniusi számla nyitó mérőállásában?',tipus:'igen_nem',mezok:['E01'],kotelezo:false,ok:'A májusi számla nincs a mappában.'}
    ];
    var miss=[];
    qs.forEach(function(q){ if(answers[q.id]!==undefined){q.valasz=answers[q.id]; if(q.mezok.length===1 && e.hasOwnProperty(q.mezok[0]) && q.id===q.mezok[0]) e[q.id]=answers[q.id];} else miss.push(q.id); });
    var trace={}, forr={};
    FIELDS.forEach(function(f){ trace[f.id]={keplet:f.megnevezes+' = Σ tételek',tetelek:[]}; forr[f.id]='mock'; });
    var tet=[];
    for(var m=1;m<=12;m++){ if(m===5) continue; var mm=(m<10?'0':'')+m; tet.push({fajl:'szamlak/villamos_energia/2025-'+mm+'_villamos_energia_szamla.pdf',hely:'Elszámolt fogyasztás',ertek:rnd(78512/11,0),egyseg:'kWh'}); }
    trace.E01={keplet:'E01 = Σ havi elszámolt fogyasztás (kWh) / 1000',tetelek:tet};
    forr.E01='szamlak/villamos_energia/*.pdf – Elszámolt fogyasztás';
    var gt=[]; for(var m2=1;m2<=12;m2++){var m3=(m2<10?'0':'')+m2; gt.push({fajl:'szamlak/foldgaz/2025-'+m3+'_foldgaz_szamla.pdf',hely:'Elszámolt',ertek:33536,egyseg:'kWh'});}
    gt.push({fajl:'szamlak/foldgaz/2025-03_foldgaz_HELYESBITO_szamla.pdf',hely:'Helyesbítés',ertek:0,egyseg:'kWh',megjegyzes:'Helyesbítő számla: az eredeti márciusi helyett'});
    trace.E03={keplet:'E03 = Σ havi gázfogyasztás (kWh) / 1000',tetelek:gt};
    trace.M01={keplet:'M01 = aktív munkavállalók 2025.12.31-én',tetelek:[{fajl:'hr/berszamfejtesi_letszam_osszesito_2025.xlsx',hely:'5. sor',ertek:1,egyseg:'fő'}]};
    trace.T01={keplet:'T01 = telephelyek összterülete',tetelek:[{fajl:'00_cegadatok.json',hely:'osszterulet_m2',ertek:1850,egyseg:'m²'}]};
    return {cegId:(opts&&opts.cegId)||'01',cegnev:'Kovászos Kenyér Kft.',ertekek:e,anomaliak:REF.anomaliak.slice(),
      anomaliaReszletek:[{kod:'HIANYZO_SZAMLA',uzenet:'A 2025. májusi villanyszámla hiányzik; a júniusi nyitó mérőállás alapján pótolva.',fajl:'szamlak/villamos_energia/2025-06_villamos_energia_szamla.pdf'},{kod:'HELYESBITO_SZAMLA',uzenet:'A márciusi gázszámlát helyesbítették – csak a helyesbítő számla számít.',fajl:'szamlak/foldgaz/2025-03_foldgaz_HELYESBITO_szamla.pdf'}],
      forrasok:forr,trace:trace,kerdesek:qs,hianyzoValaszok:miss,figyelmeztetesek:['MOCK ENGINE']};
  }
  function toSubmissionJSON(r){var o={};FIELDS.forEach(function(f){var v=r.ertekek[f.id];o[f.id]=f.tipus==='szam'?rnd(v,f.tizedes):v;});return {formatum:'MKIK-ESG-2026',ceg:r.cegId,ertekek:o,anomaliak:r.anomaliak,forrasok:r.forrasok};}
  function toCSV(r){var s=toSubmissionJSON(r);var out=['#formatum;MKIK-ESG-2026','#ceg;'+s.ceg,'mezo;ertek'];Object.keys(s.ertekek).forEach(function(k){var v=s.ertekek[k];out.push(k+';'+(typeof v==='boolean'?(v?'igen':'nem'):String(v).replace('.',',')));});out.push('#anomaliak;'+s.anomaliak.join(','));return out.join('\n');}
  g.LabnyomEngine={compute:compute,toSubmissionJSON:toSubmissionJSON,toCSV:toCSV,FIELDS:FIELDS,__mock:true};
})(typeof self!=='undefined'?self:this);
