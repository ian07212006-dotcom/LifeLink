windows terminal/ vs terminal
-since hindi pa need backend, need pala gumawa ng manage pieee

-sa terminal (test run)

mkdir C:\lifelink-sample     
cd C:\lifelink-sample

-btw kasama talaga yung repo sa dulo after link
git clone <yung link ng repo> repo

dir repo\frontend 

cd repo
git checkout frontend-accounts-fix
cd ..

-paste lang nang paste
mkdir site
cd site
python -m venv venv
.\venv\Scripts\Activate.ps1

pip install django
django-admin startproject preview .
dir

Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned

-coconnect frontend
Copy-Item -Recurse ..\repo\frontend\accounts .\accounts

code. 

-pag pinaste code . (with space) pupunta sa folder kineme

-sa settings.py under nung preview fld
lagay sa "Installed apps" yung    'accounts',   

- paste lang sa urls under nung preview (source code)
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
]
 

then try runserver na (python manage.py runserver tas copy yung url then dugtong \accounts\login)
