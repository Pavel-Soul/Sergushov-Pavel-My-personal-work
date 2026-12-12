"""Локальный прототип для разбора одной серии снимков в саду."""
from io import BytesIO

import pandas as pd
import streamlit as st
from PIL import Image

from download import prepare
from orchard import ROOT, RU, load_model, predict, rgb

st.set_page_config(page_title='Яблоневый сад', page_icon='🍃', layout='wide')
st.title('Осмотр листьев яблони')
st.write('Загрузите по одному фото на лист. Выберите один участок и одну дату для всей серии.')
st.info('Модель может ошибаться на естественном фоне. На полевых данных модель часто путала ржавчину с чёрной гнилью. Все выводы проверяет специалист.')


@st.cache_resource
def classifier():
    prepare()
    return load_model()


with st.sidebar:
    st.header('Условия осмотра')
    area = st.text_input('Участок', 'Сад № 1')
    day = st.date_input('Дата осмотра')
    threshold = st.slider('Порог оценки модели', 0.0, 1.0, 0.80, 0.05)
    st.caption('Ниже порога и при выборе другого растения выводим «Уточнить». '
               'Порог служит для сортировки. При 0,80 на полевых фото ни один случай ржавчины не распознан верно.')
    demo = st.checkbox('Использовать 8 примеров', value=True)

if demo:
    files = [(p.name, p.read_bytes()) for p in sorted((ROOT / 'examples').glob('*.jpg'))]
    st.caption('Демонстрация на уменьшенных копиях из двух источников. Метрики исследования рассчитаны на оригиналах.')
else:
    uploads = st.file_uploader('Фотографии листьев', type=['jpg', 'jpeg', 'png'],
                               accept_multiple_files=True)
    files = [(f.name, f.getvalue()) for f in uploads]

if not files:
    st.stop()
if len(files) > 40:
    st.warning('Разделите серию на группы до 40 файлов.')
    st.stop()

if st.button('Проверить фотографии', type='primary'):
    photos, names = [], []
    for name, raw in files:
        try:
            photo = rgb(BytesIO(raw))
            photo.thumbnail((1600, 1600))
            photos.append(photo)
            names.append(name)
        except (OSError, ValueError, Image.DecompressionBombError):
            st.warning(f'Не удалось прочитать файл {name}')
    if not photos:
        st.stop()

    with st.spinner('Запускаю ViT. При первом запуске загрузятся веса модели.'):
        model = classifier()
        predictions = []
        for i in range(0, len(photos), 8):
            predictions.extend(predict(model, photos[i:i+8]))

    rows = []
    for name, result in zip(names, predictions):
        label = result['pred']
        if label == 'other' or result['score'] < threshold:
            action = 'Уточнить'
        elif label == 'healthy':
            action = 'Без явных признаков'
        else:
            action = 'Осмотреть в первую очередь'
        rows.append({'Участок': area, 'Дата': str(day), 'Файл': name,
                     'Гипотеза': RU[label], 'Оценка': round(result['score'], 4),
                     'Решение': action, 'Класс ViT': result['label38']})
    df = pd.DataFrame(rows)
    priority = int(df['Решение'].eq('Осмотреть в первую очередь').sum())
    a, b, c = st.columns(3)
    a.metric('Проверено фото', len(df))
    b.metric('Приоритетный осмотр', f'{priority} из {len(df)}')
    c.metric('Уточнить', int(df['Решение'].eq('Уточнить').sum()))
    if priority:
        st.warning('Обнаружены возможные признаки заболевания. Сначала осмотрите отмеченные листья на месте.')
    st.caption('Количество фотографий не показывает число больных деревьев. Смешанные заболевания модель не выделяет.')
    st.dataframe(df, hide_index=True)
    st.download_button('Скачать журнал CSV', df.to_csv(index=False).encode('utf-8-sig'),
                       file_name=f'leaves_{day}.csv', mime='text/csv', on_click='ignore')
    cols = st.columns(3)
    for i, photo in enumerate(photos):
        with cols[i % 3]:
            st.image(photo, width=290)
            st.write(f"{names[i]} · {rows[i]['Гипотеза']} · {rows[i]['Оценка']:.1%}")
            st.caption(rows[i]['Решение'])
