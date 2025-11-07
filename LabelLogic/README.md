# Label Logic — Alpha
Phone-native QR scanning → Flask app for warehouse moves.

## Quick Start (Mac)
1) Open Terminal in this folder:
```bash
cd LabelLogic
python3 -m venv .venv && source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 app.py
```
2) On your phone (same Wi‑Fi), scan a QR that points to:
```
http://10.22.43.166:5000/scan?sku=SP400-XL&loc=B3&qty=1
```
3) First time, it seeds demo data and users.
   - Admin PINs: Marcus=1234, Alex=2233, David=3344
   - QC: Jasmine=4455
   - Workers: Cordell=1111, Isreal=2222, Lupe=3333, Dylon=4444, Jesus=5555, Jakyle=6666, Qaun=7777

## Make QR labels
Encode this text into your QR generator of choice:
```
http://10.22.43.166:5000/scan?sku=SP400-XL&loc=B3&qty=1
```
Use Avery 5160 if you like — 30 per sheet.

## Notes
- This is a demo. Change SECRET_KEY and PINs before any real use.
- Inventory guards prevent negative picks and require valid locations.
- Admin/QC can see Dashboard; Workers see operational pages.
