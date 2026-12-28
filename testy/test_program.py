"""Pełny przebieg: aktualizacja bazy 1.0.2, urlopy, karty, historia serwisowa, eksport, uprawnienia."""
from app.db import SCHEMA_VERSION as db_wersja
import datetime as dt
import io
import os
import sqlite3
import subprocess
import sys
import zipfile

from openpyxl import load_workbook

from pomoc import PW, ROOT, Klient, Serwer, baza, ok

sys.path.insert(0, str(ROOT))
from app.config import APP_VERSION as WERSJA  # noqa: E402


def iso(d):
    return d.isoformat()


def test_calosc(tmp_path):
    with Serwer(baza("1.0.2", tmp_path / "dane")) as srv:
        q = srv.q
        T = dt.date.today()
        Y = T.year
        ok("user_version",q("pragma user_version")[0][0]==db_wersja)
        ok("migracja historii",[r[:3] for r in q("select term_id,kind,cost from service_history")]==[(1,"przeglad",149.0)])
        k=list((srv.dane / "kopie").glob(f"*przed-{WERSJA}*")); ok("kopia przed",len(k)==1)
        z=zipfile.ZipFile(k[0]); (tmp_path / "k.db").write_bytes(z.read([n for n in z.namelist() if n.endswith(".db")][0]))
        ok("kopia=stara baza",sqlite3.connect(tmp_path / "k.db").execute("pragma user_version").fetchone()[0]==0)
        c = Klient(srv, "szef")
        for u in "/ /panel/rodzaje /panel/pola /urlopy /urlopy/nowy /urlopy/limity /m/employees /m/vehicles /m/machines /m/employees/1 /m/vehicles/1 /m/machines/1 /m/employees/nowy /m/vehicles/nowy /m/employees/1/edycja /m/vehicles/1/edycja /terminy/1 /terminy/3 /terminy/3/wykonane /terminy/4/wykonane /pomoc /panel /panel/ustawienia /panel/kopie /panel/dziennik /m/employees/1/zmiany /m/vehicles/1/zmiany /m/vehicles/1/historia/nowy /m/vehicles/1/historia/druk /historia/1/edycja /m/employees/1/sprzet/nowy /m/employees/1/uprawnienia/nowy /panel/kopie".split(): c.get(u)
        # pojazd tylko z rejestracją
        r=c.post("/m/vehicles/nowy",{"registration":"wa 77777"}); ok("pojazd bez nazwy","WA 77777" in r.text)
        r=c.post("/m/vehicles/nowy",{"name":"X"}); ok("rejestracja wymagana","wymagan" in r.text and q("select count(*) from vehicles")[0][0]==2)
        ok("lista bez powtórki",c.get("/m/vehicles").text.count("WA 77777")<=2)
        # limity
        f={"year":Y-1}; f.update({"days_1":20,"on_demand_1":4,"carry_over_1":""}); c.post("/urlopy/limity",f)
        c.post("/urlopy/limity",{"year":Y,"days_1":26,"on_demand_1":4,"carry_over_1":"","days_2":20,"on_demand_2":4,"carry_over_2":3})
        ok("limity",q("select count(*) from leave_limits")[0][0]==3)
        ok("limit zły","na żądanie nie mogą" in c.post("/urlopy/limity",{"year":Y,"days_1":3,"on_demand_1":4,"carry_over_1":""}).text)
        past=[iso(T-dt.timedelta(days=i)) for i in (10,9,8)]; fut=[iso(T+dt.timedelta(days=i)) for i in (1,2)]
        r=c.post("/urlopy/nowy",{"employee_id":1,"kind":"wypoczynkowy","days":",".join(past),"note":"","back":"/urlopy"}); ok("urlop",'Zapisano' in r.text)
        r=c.post("/urlopy/nowy",{"employee_id":1,"kind":"na_zadanie","days":iso(T),"back":"/m/employees/1"})
        r=c.post("/urlopy/nowy",{"employee_id":1,"kind":"wypoczynkowy","days":",".join(fut),"remind":1,"remind_days":2,"responsible":1,"back":"/m/employees/1"})
        r=c.post("/urlopy/nowy",{"employee_id":1,"kind":"zwolnienie","days":iso(T-dt.timedelta(days=12)),"note":"tajneL4","remind":1,"remind_days":2})
        code = ("from app import leave; print(repr([leave.balance(1,%d),leave.balance(1,%d,False),leave.balance(2,%d),leave.balance(1,%d)]))" % (Y, Y, Y + 1, Y + 1))
        b = eval(subprocess.check_output([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "NIEZAPOMINAJKA_DANE": str(srv.dane)}))
        a = b[0]
        ok("licznik",(a["total"],a["used"],a["planned"],a["left"])==(46,4,2,40)); ok("zaległe najpierw",a["carry_left"]==14)
        ok("bieżące najpierw",b[1]["carry_left"]==20 and b[1]["current_left"]==20); ok("na żądanie",a["on_demand_left"]==3)
        ok("L4 poza",a["other"]["zwolnienie"]==1); ok("przeniesienie",b[2]["carry"]==23 and b[3]["carry"]==40)
        ok("przypomnienie",q("select count(*) from terms where module='employees' and object_id=1")[0][0]==2)
        r=c.post("/urlopy/nowy",{"employee_id":1,"kind":"inny","days":fut[0]}); ok("konflikt","ma już wpis" in r.text)
        ok("brak dni","co najmniej jeden" in c.post("/urlopy/nowy",{"employee_id":1,"kind":"inny","days":""}).text)
        lid=q("select id from leaves where term_id is not null")[0][0]; c.get(f"/urlopy/{lid}/edycja")
        c.post(f"/urlopy/{lid}/edycja",{"employee_id":1,"kind":"wypoczynkowy","days":fut[1],"remind":1,"remind_days":2,"responsible":1})
        ok("edycja przesuwa termin",q("select due_date from terms t join leaves l on l.term_id=t.id")[0][0]==fut[1])
        od=[iso(T-dt.timedelta(days=i)) for i in range(20,24)]
        r=c.post("/urlopy/nowy",{"employee_id":1,"kind":"na_zadanie","days":",".join(od)}); ok("przekroczone na żądanie","przekroczono limit urlopu na żądanie" in r.text)
        c.get("/urlopy?m=%s"%(iso(T)[:7])); ok("karta L4 dla właściciela","tajneL4" in c.get("/m/employees/1").text)
        # sprzęt / uprawnienia / karta
        c.post("/m/employees/1/sprzet/nowy",{"name":"Telefon","number":"SN1","issued_on":past[0]}); c.post("/m/employees/1/sprzet/1/zwrot"); ok("zwrot",q("select returned_on from employee_items")[0][0]==iso(T))
        c.post("/m/employees/1/sprzet/nowy",{"name":"Klucze","issued_on":past[0]})
        vu=iso(T+dt.timedelta(days=20)); c.post("/m/employees/1/uprawnienia/nowy",{"name":"UDT wózki","valid_until":vu,"remind":1,"remind_days":""})
        lt=q("select term_id from employee_licenses")[0][0]; ok("termin uprawnienia",lt)
        c.get(f"/terminy/{lt}/wykonane"); n2=iso(T+dt.timedelta(days=800)); c.post(f"/terminy/{lt}/wykonane",{"done_date":iso(T),"plan_next":1,"next_date":n2}); ok("odnowienie uprawnienia",q("select valid_until from employee_licenses")[0][0]==n2)
        c.get("/m/employees/1/uprawnienia/1/edycja")
        r=c.post("/m/employees/2/edycja",{"first_name":"Ewa","last_name":"Testowa","department":"Biuro","supervisor_id":1,"private_notes":"PoufneXYZ","emergency_name":"Adam","emergency_phone":"111111112"}); ok("karta 2","PoufneXYZ" in r.text and "Jan Przykładowy" in r.text and "Biuro" in r.text)
        ok("podwładni","Ewa Testowa" in c.get("/m/employees/1").text); c.get("/m/employees/2/edycja")
        r=c.post("/m/employees/2/edycja",{"first_name":"Ewa","last_name":"Testowa","supervisor_id":2}); ok("sam sobie przełożonym",q("select supervisor_id from employees where id=2")[0][0]!=2)
        c.post("/m/employees/2/edycja",{"first_name":"Ewa","last_name":"Testowa","supervisor_id":1,"private_notes":"PoufneXYZ"})
        c.get("/m/employees/1"); c.post("/zalaczniki",{"module":"employees","object_id":1,"file_category":"umowy","back":"/m/employees/1"},files={"files":("umowa.pdf",b"%PDF-1.4\n%%EOF\n","application/pdf")})
        aid=q("select id,category from attachments"); ok("kategoria",aid and aid[0][1]=="umowy"); c.post(f"/zalaczniki/{aid[0][0]}/kategoria",{"file_category":"badania"}); ok("zmiana kategorii",q("select category from attachments")[0][0]=="badania")
        # historia
        c.get("/terminy/3/wykonane"); r=c.post("/terminy/3/wykonane",{"done_date":iso(T),"to_history":1,"h_kind":"serwis","h_meter":"abc","h_cost":"12,50"}); ok("zły licznik","liczbą całkowitą" in r.text and 'value="abc"' in r.text)
        r=c.post("/terminy/3/wykonane",{"done_date":iso(T),"to_history":1,"h_kind":"serwis","h_meter":"1 200","h_cost":"1 012,50","h_description":"Olej","h_contractor":"ABC"},files={"files":("f.pdf",b"%PDF-1.4\n%%EOF\n","application/pdf")})
        r=c.get("/m/machines/1"); ok("wpis w karcie","1\u00a0012,50 zł" in r.text and "f.pdf" in r.text)
        c.get("/terminy/3"); c.post("/terminy/3/przywroc"); ok("cofnięcie",q("select count(*) from service_history where module='machines'")[0][0]==0 and q("select count(*) from attachments where term_id=3")[0][0]==1)
        c.post("/terminy/3/wykonane",{"done_date":iso(T),"to_history":1,"h_kind":"serwis","h_meter":"1200","h_cost":"99"}); c.get("/terminy/3"); c.post("/terminy/3/usun"); ok("wpis zostaje po usunięciu terminu",q("select count(*),term_id from service_history where module='machines'")[0]==(1,None)); ok("plik zostaje","f.pdf" in c.get("/m/machines/1").text)
        c.get("/m/vehicles/1"); c.post("/m/vehicles/1/historia/nowy",{"h_done_on":past[0],"h_kind":"naprawa","h_meter":"150000","h_cost":"300","h_result":"pozytywny"})
        r=c.post("/m/vehicles/1/historia/nowy",{"h_done_on":past[1],"h_kind":"opony","h_meter":"140000"}); ok("cofnięty licznik","Sprawdź licznik" in r.text)
        r=c.get("/m/vehicles/1?rodzaj=opony&rok="+str(Y)); ok("filtr","Wpisów: 1" in r.text)
        ok("druk bez kosztów","300,00" not in c.get("/m/vehicles/1/historia/druk?koszty=0").text and "300,00" in c.get("/m/vehicles/1/historia/druk").text)
        w=load_workbook(io.BytesIO(c.get("/eksport/historia/vehicles/1.xlsx").content)); ok("xlsx historia",w.active.max_row==4)
        w=load_workbook(io.BytesIO(c.get(f"/eksport/urlopy.xlsx?rok={Y}").content)); ok("xlsx urlopy",len(w.sheetnames)==2)
        c.get("/eksport/urlopy.csv"); i=c.get("/eksport/urlopy.ics"); ok("ics","BEGIN:VEVENT" in i.text and "Urlop" in i.text)
        for m in ("employees","vehicles","machines"): c.get(f"/eksport/m/{m}.xlsx"); c.get(f"/m/{m}/1/zmiany")
        c.get("/eksport/kalendarz.ics"); c.get("/eksport/terminy.xlsx")
        # konta
        def user(n,emp="",**perms):
            c.get("/panel/uzytkownicy/nowy"); c.post("/panel/uzytkownicy/nowy",{"username":n,"full_name":n,"role":"user","employee_id":emp,"password":PW,"active":1,"notify_channel":"none","confirm_password":PW,**{x:(2 if x.startswith("s_") else 1) for x in perms}}); 
            q("update users set must_change_password=0"); return Klient(srv, n)
        # od 1.2.0 eksport i wydruki to osobna zgoda (s_export)
        v=user("podglad",p_employees_view=1,p_vehicles_view=1,s_export=1); e=user("ewa",2,s_export=1); j=user("jan",1,s_export=1); o=user("obcy")
        t=v.get("/m/employees/1").text; ok("podgląd: bez L4","tajneL4" not in t and "Zwolnienie" not in t); ok("podgląd: bez historii zmian","Historia zmian" not in t)
        ok("podgląd: bez poufnych","PoufneXYZ" not in v.get("/m/employees/2").text)
        t=v.get("/m/vehicles/1").text; ok("podgląd: bez kosztów","300,00" not in t); ok("druk podgląd","300,00" not in v.get("/m/vehicles/1/historia/druk?koszty=1").text)
        w=load_workbook(io.BytesIO(v.get("/eksport/historia/vehicles/1.xlsx?koszty=1").content)); ok("xlsx podgląd bez kosztu",w.active.max_column==7)
        s=v.get("/eksport/m/employees.csv").text; ok("eksport bez poufnych","PoufneXYZ" not in s and "poufne" not in s.lower())
        ok("csv urlopy podgląd","tajneL4" not in v.get("/eksport/urlopy.csv").text and "Zwolnienie" not in v.get("/eksport/urlopy.ics").text)
        for u in ("/urlopy/nowy","/urlopy/limity","/urlopy/1/edycja","/m/employees/1/zmiany","/m/employees/1/sprzet/nowy","/m/vehicles/1/historia/nowy","/m/machines/1/historia/druk","/historia/1/edycja"): v.get(u,403)
        v.post("/urlopy/nowy",{"employee_id":1,"days":fut[0],"kind":"inny"},403); v.post("/urlopy/1/usun",{},403); v.post("/historia/1/usun",{},403); v.post("/m/employees/1/sprzet/2/zwrot",{},403)
        t=e.get("/urlopy").text; ok("ewa: tylko swoje","Testowa" in t and "Przykładowy" not in t); ok("ewa eksport","Przykładowy" not in e.get("/eksport/urlopy.csv").text)
        e.get("/m/employees/1",403); t=j.get("/eksport/urlopy.csv").text; ok("jan widzi swoje L4","Zwolnienie" in t); j.get("/urlopy?m="+past[0][:7])
        o.get("/urlopy",403); o.get("/eksport/urlopy.xlsx",403); ok("obcy: brak linku",'href="/urlopy"' not in o.get("/").text)
        # ustawienie
        r=c.get("/panel/ustawienia").text; ok("ustawienie jest","leave_carry_first" in r)
        c.post("/urlopy/1/usun"); ok("usunięcie urlopu",q("select count(*) from leave_days where leave_id=1")[0][0]==0)
        # usuwanie pojazdu i pracownika z powiązaniami
        c.get("/m/vehicles/1"); c.post("/m/vehicles/1/usun"); ok("historia znika z pojazdem",q("select count(*) from service_history where module='vehicles'")[0][0]==0)
        c.get("/m/employees/1"); c.post("/m/employees/1/usun"); ok("urlopy znikają",q("select count(*) from leaves")[0][0]==0 and q("select supervisor_id from employees where id=2")[0][0] is None)
        assert q("pragma foreign_key_check") == [] and q("pragma integrity_check") == [("ok",)]
        assert "Traceback" not in srv.tekst()
