"""Léxicos y utilidades de texto (español e inglés) para el análisis heurístico.

Las listas son señales, no reglas: una coincidencia indica algo para revisar,
no que el título o el guion estén bien o mal.
"""
import collections
import re
import unicodedata

STOP = set('''a al algo algunas algunos ante antes aquí así aun aunque bajo bien cada casi como cómo con contra cual cuál
cuando de del desde donde dónde durante e el él ella ellas ellos en entre era es esa ese eso esta está estas este esto
estos fue fueron ha hace hacia han hasta hay la las le les lo los más me mi mis mucho muy nada ni no nos nuestra nuestro
o otra otro para pero poco por porque que qué quien se sea ser si sí sin sobre son su sus tan también te tiene todo
todos tu tú tus un una uno unos y ya yo vos voy va van video videos hoy aquí acá eh este esta
the a an and or but of to in on for with at by from is are was were be been it its this that these those as
i you he she we they my your our their me him her us them not no so if then than too very can will just do does did
have has had what how why when where who which all any more most some such only own same also into about over out up
'''.split())

CURIOSITY = ['secreto', 'nadie', 'verdad', 'realmente', 'en realidad', 'por qué', 'oculto', 'descubrí', 'nunca',
             'lo que nadie', 'esto pasa', 'qué pasa', 'sorprendente', 'increíble', 'misterio', 'no sabías',
             'error', 'errores', 'evita', 'deja de', 'antes de', 'después de', 'cambió', 'funciona', 'probé',
             'secret', 'nobody', 'truth', 'actually', 'really', 'why', 'hidden', 'never', 'what happens',
             'mistake', 'mistakes', 'stop', 'before', 'after', 'changed', 'works', 'i tried', 'tested']
EMOTION = ['mejor', 'peor', 'brutal', 'épico', 'increíble', 'locura', 'loco', 'impactante', 'fácil', 'rápido',
           'gratis', 'definitivo', 'perfecto', 'imposible', 'extremo', 'enorme', 'gigante', 'terrible', 'genial',
           'best', 'worst', 'insane', 'crazy', 'epic', 'easy', 'fast', 'free', 'ultimate', 'perfect',
           'impossible', 'extreme', 'huge', 'terrible', 'amazing', 'récord', 'record', 'récord mundial',
           'world record', 'primero', 'primera vez', 'first', 'nunca visto', 'más raro', 'rarest']
CLICKBAIT_RISK = ['no vas a creer', 'te sorprenderá', 'impactante', 'urgente', 'última hora', 'shock',
                  'you won\'t believe', 'shocking', 'gone wrong', 'not clickbait', 'no clickbait']
INTRO_FLUFF = ['hola a todos', 'hola chicos', 'hola gente', 'qué tal', 'bienvenidos', 'bienvenidas',
               'mi nombre es', 'me llamo', 'antes de empezar', 'antes de comenzar', 'no olvides suscribirte',
               'suscríbete', 'suscribite', 'dale like', 'deja tu like', 'activa la campanita', 'campanita',
               'hello everyone', 'hey guys', 'welcome back', 'my name is', 'before we start', 'before we begin',
               'subscribe', 'hit the like', 'smash that', 'notification bell']
PROMISE = ['en este video', 'hoy te voy a', 'hoy vamos a', 'te voy a mostrar', 'te voy a enseñar', 'vas a aprender',
           'vas a ver', 'al final de este video', 'te explico', 'descubrirás', 'aprenderás', 'te enseño',
           'te muestro', 'es para ti', 'es para vos', 'si nunca', 'el secreto', 'el truco', 'la clave',
           'paso a paso', 'te cuento', 'vamos a ver',
           'in this video', "i'm going to show", 'i will show', "you'll learn", 'you will learn', 'by the end',
           "we're going to", 'today we']
OPEN_LOOP = ['más adelante', 'al final', 'en un momento', 'ahora vamos', 'pero antes', 'quédate', 'quedate',
             'te lo cuento', 'ya vas a ver', 'spoiler', 'lo veremos', 'más tarde', 'te prometía', 'te prometí',
             'luego te', 'después te', 'ahora verás', 'espera a ver', 'esperá a ver', 'no te lo pierdas',
             'later in this video', 'at the end', 'in a moment', 'stick around', 'stay tuned', 'but first',
             "we'll get to", 'coming up']
CONTRAST = ['pero', 'sin embargo', 'aunque', 'en cambio', 'el problema', 'resulta que', 'de repente', 'excepto',
            'but', 'however', 'although', 'the problem', 'turns out', 'suddenly', 'except', 'instead']
CTA = ['suscríbete', 'suscribite', 'suscribirte', 'suscríbanse', 'like', 'comenta', 'comentá', 'comentarios',
       'campanita', 'link en la descripción', 'enlace en la descripción', 'patreon', 'membresía', 'únete',
       'subscribe', 'comment', 'link in the description', 'join', 'merch', 'sponsor', 'patrocinador', 'patrocina']
OUTRO = ['para terminar', 'para cerrar', 'en conclusión', 'en resumen', 'y eso es todo', 'eso fue todo',
         'nos vemos en el próximo', 'hasta la próxima', 'chau', 'adiós', 'gracias por ver',
         'to wrap up', 'in conclusion', "that's it", 'see you in the next', 'thanks for watching', 'bye']
FILLERS = ['eh', 'em', 'este', 'o sea', 'bueno', 'digamos', 'tipo', 'como que', 'básicamente', 'literalmente',
           'la verdad', 'um', 'uh', 'like', 'you know', 'basically', 'literally', 'i mean', 'kind of', 'sort of']
SECOND_PERSON = ['tú', 'tu', 'te', 'tus', 'vos', 'usted', 'ustedes', 'tienes', 'tenés', 'puedes', 'podés',
                 'you', 'your', "you're"]
FIRST_PERSON = ['yo', 'mi', 'me', 'mis', 'probé', 'hice', 'intenté', 'gasté', 'compré', 'viví', 'abrí', 'conseguí',
                'gané', 'perdí', 'rompí', 'jugué', 'encontré', 'descubrí', 'logré', 'construí', 'sobreviví', 'pasé',
                'i', 'my', "i'm", 'i tried', 'i spent', 'i bought']
YEAR = re.compile(r'\b(19|20)\d{2}\b')
NUMBER = re.compile(r'\b\d+[\d.,]*\s*(%|k|m|mil|usd|€|\$)?', re.I)
MONEY = re.compile(r'(\$|€|usd|dólares|pesos|euros)\s*\d|\d+\s*(\$|€|usd|dólares|pesos|euros)', re.I)
EMOJI = re.compile('[\U0001F300-\U0001FAFF☀-➿\U0001F000-\U0001F2FF]')
URL = re.compile(r'https?://[^\s)]+')
HASHTAG = re.compile(r'(?<![\w&])#([^\s#.,!?;:()\[\]"\']+)', re.U)


def strip_accents(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')


def norm(text):
    return strip_accents((text or '').lower())


def words(text):
    return re.findall(r"[a-záéíóúüñçàèìòùâêîôûäëïöü0-9']+", (text or '').lower())


def content_words(text):
    return [w for w in words(text) if w not in STOP and len(w) > 2 and not w.isdigit()]


def find_terms(text, terms):
    """Devuelve los términos de la lista presentes (coincidencia de palabra completa, sin tildes)."""
    t = ' ' + re.sub(r'[^\w\s\']', ' ', norm(text)) + ' '
    found = []
    for term in terms:
        n = norm(term)
        if re.search(r'(?<!\w)' + re.escape(n) + r'(?!\w)', t):
            found.append(term)
    return sorted(set(found))


def count_terms(text, terms):
    t = ' ' + re.sub(r'[^\w\s\']', ' ', norm(text)) + ' '
    total = 0
    for term in terms:
        total += len(re.findall(r'(?<!\w)' + re.escape(norm(term)) + r'(?!\w)', t))
    return total


def ngrams(tokens, n):
    return [' '.join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)]


def top_phrases(texts, n_max=3, limit=15, min_count=2):
    """Frases (1-3 palabras) más frecuentes sin palabras vacías en los extremos."""
    counter = collections.Counter()
    for text in texts:
        toks = words(text)
        seen = set()
        for n in range(1, n_max + 1):
            for g in ngrams(toks, n):
                parts = g.split()
                if parts[0] in STOP or parts[-1] in STOP or any(len(p) < 2 for p in parts) or parts[0].isdigit():
                    continue
                if g not in seen:  # contar documentos, no repeticiones
                    counter[g] += 1
                    seen.add(g)
    return [(g, c) for g, c in counter.most_common(limit * 4) if c >= min_count][:limit]


def caps_ratio(text):
    ws = [w for w in re.findall(r'[A-Za-zÁÉÍÓÚÑ]{3,}', text or '')]
    return sum(1 for w in ws if w.isupper()) / len(ws) if ws else 0.0


def stem(word):
    """Raíz aproximada por prefijo: «amasar», «amases» y «amasado» comparten «amasa»."""
    return word[:5] if len(word) > 5 else word


def lexical_diversity(tokens):
    return len(set(tokens)) / len(tokens) if tokens else 0.0
